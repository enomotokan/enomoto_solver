"""(analysis/cpsat_20261202/worker.py を写して、CP-SAT の改善解を出した部品の名前とログの保存を足したもの)
1 回の求解をして、結果を JSON 1 行で標準出力に出す (run.py から子プロセスで呼ぶ)。
python worker.py {ours|cpsat} 問題.mps 秒 スレッド 種

- ours: 当方の既定 (scripts/run_miplib_benchmark.py の worker_ours と同じ呼び方)。`ENOMOTO_MIP_TRACE_INC=1` の
  stderr の `MIP-INC 秒 値` 行から暫定解の履歴を取る (値は最小化形。最大化の問題は最後の目的値と符号を合わせる)。
- cpsat: OR-Tools CP-SAT (model_builder で MPS を読み、solver "sat")。`log_search_progress` のログの `#数字 秒 best:値` 行から
  暫定解の履歴を取る (ログの値は丸めて出るので、最後の値は solver の objective_value で置き換える)。
  CP-SAT は連続変数を整数に倍率をかけて近似する (MPModel からの変換) ので、返った解を元の問題で確かめる (highspy で読み、
  行・上下限・整数性の破れの最大を `viol` に残す)。
出力: status (optimal / feasible / infeasible / time_limit / ...)・objective・bound・time・first_solution_time・trace [[秒, 値], ...]・viol。
秒は求解の呼び出しの始まりから (読み込みを含まない)。"""
import json, math, os, re, subprocess, sys, time
from pathlib import Path

WT = Path(__file__).resolve().parents[2]


def check_viol(mps, x):
    """元の問題での破れの最大 (行・上下限は絶対の破れ、整数性は端数)。x は MPS の列の順"""
    import highspy, numpy as np
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps))
    lp = h.getLp()
    n = lp.num_col_
    x = np.asarray(x, dtype=float)
    if len(x) != n:
        return None
    A = lp.a_matrix_
    st, ix, va = np.asarray(A.start_), np.asarray(A.index_), np.asarray(A.value_)
    ax = np.zeros(lp.num_row_)
    for j in range(n):
        if x[j] != 0.0:
            ax[ix[st[j]:st[j + 1]]] += va[st[j]:st[j + 1]] * x[j]
    lo, up = np.asarray(lp.row_lower_), np.asarray(lp.row_upper_)
    v = 0.0
    if lp.num_row_:
        v = max(v, float(np.max(np.maximum(lo - ax, 0.0))), float(np.max(np.maximum(ax - up, 0.0))))
    cl, cu = np.asarray(lp.col_lower_), np.asarray(lp.col_upper_)
    v = max(v, float(np.max(np.maximum(cl - x, 0.0))), float(np.max(np.maximum(x - cu, 0.0))))
    integ = lp.integrality_
    if len(integ):
        isint = np.array([int(t) != 0 for t in integ])
        if isint.any():
            xi = x[isint]
            v = max(v, float(np.max(np.abs(xi - np.round(xi)))))
    obj = float(np.dot(np.asarray(lp.col_cost_), x) + lp.offset_)
    return v, obj


def ours(mps, tl, th, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_TRACE_INC="1")
    # 取り直し用 (retrace.py): `CPSAT_OURS_ENV="名前=値 ..."` の設定を足す (段階 1 の版の既定にそろえるため)
    for kv in os.environ.get("CPSAT_OURS_ENV", "").split():
        k, v = kv.split("=", 1); env[k] = v
    p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 600)
    res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    tr = []
    for l in p.stderr.splitlines():
        if l.startswith("MIP-INC "):
            _, t, z = l.split(); tr.append([float(t), float(z)])
    obj = res.get("objective")
    if tr and isinstance(obj, (int, float)) and math.isfinite(obj) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]  # 最大化の問題
    st = str(res.get("status") or "").lower()
    return {"status": st, "objective": obj, "bound": res.get("bound"), "time": res.get("time"), "nodes": res.get("nodes"),
            "first_solution_time": res.get("first_solution_time"), "trace": tr}


def cpsat(mps, tl, th, seed):
    # 子プロセスで解き、C++ のログ (stdout・stderr) を取る
    code = r"""
import json, sys, time
from ortools.linear_solver.python import model_builder as mb
mps, tl, th, seed = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
m = mb.Model()
if not m.import_from_mps_file(mps):
    print("RESULT " + json.dumps({"status": "read_error"})); sys.exit()
s = mb.Solver("sat"); s.enable_output(True); s.set_time_limit_in_seconds(tl)
s.set_solver_specific_parameters(f"num_workers:{th} random_seed:{seed} log_search_progress:true")
t0 = time.time(); print(f"T0 {t0!r}", flush=True)
st = s.solve(m); t = time.time() - t0
ok = st in (mb.SolveStatus.OPTIMAL, mb.SolveStatus.FEASIBLE)
x = [float(v) for v in s.values(m.get_variables())] if ok else None
def num(v):
    # 解なし (INFEASIBLE など) のとき下界は pandas の NA で返るので None にする (以前はここで JSON にできず crash と記録された)
    try:
        v = float(v)
        return v if v == v else None
    except (TypeError, ValueError):
        return None
print("RESULT " + json.dumps({"status": st.name.lower(), "objective": num(s.objective_value) if ok else None,
      "bound": num(s.best_objective_bound), "time": t, "wall": num(s.wall_time), "x": x}), flush=True)
"""
    p = subprocess.run([sys.executable, "-c", code, str(mps), str(tl), str(th), str(seed)], capture_output=True, text=True, timeout=tl + 600)
    out = p.stdout + "\n" + p.stderr
    rl = [l for l in out.splitlines() if l.startswith("RESULT ")]
    if not rl:
        return {"status": "crash", "returncode": p.returncode, "tail": out[-500:]}
    r = json.loads(rl[-1][7:])
    # ログ全体は logs/問題_種.log.gz に残す (コミットしない)
    import gzip
    (Path(__file__).resolve().parent / "logs").mkdir(exist_ok=True)
    with gzip.open(Path(__file__).resolve().parent / "logs" / f"{Path(mps).stem}_s{seed}.log.gz", "wt") as f:
        f.write(out)
    tr, inc = [], []
    for l in out.splitlines():
        mm = re.match(r"#(\d+)\s+([0-9.]+)s\s+best:(\S+)", l)
        if mm:
            tr.append([float(mm.group(2)), float(mm.group(3))])
        # 改善解の行 `#数字 秒 best:値 next:[...] 部品名 (...)` の部品名 (analysis/cpsatab_20261202/one.py と同じ取り方)
        mm = re.match(r"#(\d+)\s+([0-9.]+)s\s+best:(\S+)\s+next:\[[^\]]*\]\s+(.*)$", l)
        if mm:
            inc.append([float(mm.group(2)), float(mm.group(3)), re.sub(r"\s*\(.*$", "", mm.group(4)).strip()])
    x = r.pop("x", None)
    if x is not None:
        cv = check_viol(mps, x)
        if cv is not None:
            r["viol"], r["obj_check"] = cv
        if tr:
            tr[-1][1] = r["objective"]
    r["trace"] = tr
    r["inc"] = inc
    r["first_solution_time"] = tr[0][0] if tr else None
    return r


if __name__ == "__main__":
    kind, mps, tl, th, seed = sys.argv[1], str(Path(sys.argv[2]).resolve()), float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    print(json.dumps((ours if kind == "ours" else cpsat)(mps, tl, th, seed)))

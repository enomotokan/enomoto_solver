"""1 組の確かめ: python check.py <版> <作業場所> <問題> <並べ替えの種 (0 = 元)> <REORDER の値 (d = 既定)> → JSON 1 行。環境変数 EXTRA=NAME=値,… は当方に渡す
当方の前処理の後の問題 (対称性の行・成分分解の前、DEBUG_DUMP_PRESOLVED2) に、目的が最適値以下の点が残っているかを HiGHS で見る。
 段 a: 整数列を最適解の値に固定 (前処理で固定された列と、最適解の値が境界の外の列はそのまま)。残れば ok
 段 b: 目的 ≤ 最適値 の行を足し、最適解からの整数列の離れの和を最小にする (点が 1 つ出れば ok。実行不能と証明されたら cut)
どちらでも決まらなければ unknown。最適解の値が境界の外の整数列は out に出す"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
import highspy, numpy as np
M = Path(__file__).resolve().parents[2]
ver, W, p, seed, reo = sys.argv[1], Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5]
S = json.load(open(W / "sol" / f"{p}.json")); r = dict(p=p, seed=seed, reo=reo, extra=os.environ.get("EXTRA", ""))


def names(f):
    o, s, sec = [], set(), None
    for l in open(f):
        if l[:1] not in " \t": sec = l.split()[0] if l.split() else sec; continue
        if sec == "COLUMNS" and "'MARKER'" not in l:
            c = l.split(None, 1)
            if c and c[0] not in s: s.add(c[0]); o.append(c[0])
        elif o and sec != "COLUMNS": break
    return o


def main(t):
    src = M / f".miplib_cache/{p}.mps"
    if seed:
        q = f"{t}/{p}.mps"; subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(src), q, str(seed)], check=True); src = q
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    f = f"{t}/pre.mps"
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="2")
    if reo != "d": env["ENOMOTO_MIP_REORDER"] = reo
    env.update(x.split("=", 1) for x in r["extra"].split(",") if x)
    t0 = time.time()
    try: c = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", "120", "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=400)
    except subprocess.TimeoutExpired: return "timeout"
    r["pre_s"] = round(time.time() - t0, 1); e = c.stderr
    sg = S["sense"]; opt = sg * S["obj"]; tol = 1e-6 * max(1, abs(opt)); r["opt"] = S["obj"]
    r["inc"] = [l[5:200] for l in e.splitlines() if l.startswith("MIP: PRE") and "solution" in l][-3:]
    if not os.path.exists(f):
        js = [l for l in c.stdout.splitlines() if l.startswith("{")]
        if not js: r["rc"] = c.returncode; r["tail"] = e[-300:]; return "nodump"
        d = json.loads(js[-1]); r.update(status=d.get("status"), obj=d.get("objective"))
        if d.get("status") == "infeasible": return "cut"
        if d.get("status") == "optimal": return "ok_solved" if abs(d["objective"] - S["obj"]) <= 1e-4 * max(1, abs(opt)) else "cut"
        return "nodump"
    nm = names(src); x = np.array([S["x"].get(k, 0.0) for k in nm])
    if os.path.exists(f + ".perm"): r["reordered"] = 1; x = x[np.loadtxt(f + ".perm", dtype=int, ndmin=1)]
    r["n_in"] = len(x)
    if os.path.exists(f + ".fold"):  # 畳んだ列の値 = 倍率 × 組の λ (x − δ) の平均
        z = np.loadtxt(f + ".fold", ndmin=2); q = z[:, 0].astype(np.int64)
        if len(z) == len(x):
            k = q < 4294967295; nq = int(q[k].max()) + 1; cnt = np.bincount(q[k], minlength=nq)
            x = np.bincount(q[k], z[k, 1] * (x[k] - z[k, 2]) * z[k, 3], minlength=nq) / np.maximum(cnt, 1); r["folded"] = 1; nm = [f"y{j}" for j in range(nq)]
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("mip_feasibility_tolerance", 1e-6)
    if h.readModel(f) == highspy.HighsStatus.kError: return "readerr"
    lp = h.getLp(); n = lp.num_col_; cn = list(lp.col_names_); integ = [int(v) for v in lp.integrality_]; r.update(n0=len(x), n=n, m=lp.num_row_)
    same = n == len(x) and all(cn[j] == f"C{j}" for j in (0, n // 2, n - 1))
    if not same:
        # 列を畳んだ・足した: 番号が元の範囲なら同じ列とみなす試みはせず、目的の上限だけで見る
        r["mapped"] = 0
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); cost = np.array(lp.col_cost_)
    I = np.array([j for j in range(n) if integ and integ[j] == 1], dtype=np.int32)
    r["free_int"] = int(np.sum(lo[I] < up[I]))
    val = lambda: h.getInfo().objective_function_value
    if same:
        xi = np.round(x[I]); inn = (lo[I] <= xi) & (xi <= up[I]); fr = lo[I] < up[I]
        o = I[~inn]; r["nout_free"] = int(np.sum(~inn & fr)); r["nout_fixed"] = int(np.sum(~inn & ~fr)); r["out"] = [[int(j), nm_(j, nm, f), float(x[j]), float(lo[j]), float(up[j])] for j in o[:6]]
        k = I[inn & fr]
        h.changeColsBounds(len(k), k, np.round(x[k]), np.round(x[k])); h.setOptionValue("time_limit", 60.0); h.run()
        st = str(h.getModelStatus()).split(".")[-1]; r["a"] = st
        if h.getInfo().primal_solution_status == 2:
            r["a_obj"] = val()
            if val() <= opt + tol: return "ok"
        h.changeColsBounds(len(k), k, lo[k], up[k])
    nz = np.nonzero(cost)[0].astype(np.int32)
    if len(nz): h.addRow(-highspy.kHighsInf, opt + tol - lp.offset_, len(nz), nz, cost[nz])
    elif lp.offset_ > opt + tol: return "cut"
    if same:
        # 離れの和: 0-1 の幅の列は x* の側から、ほかの整数列は x* が端にあるときだけ数える
        c2 = np.zeros(n)
        xi = np.round(x[I]); c2[I] = np.where(xi <= lo[I], 1.0, np.where(xi >= up[I], -1.0, 0.0)) * (lo[I] < up[I])
        h.changeColsCost(n, np.arange(n, dtype=np.int32), c2)
    else: h.changeColsCost(n, np.arange(n, dtype=np.int32), np.zeros(n))
    h.setOptionValue("mip_max_improving_sols", 1); h.setOptionValue("time_limit", float(os.environ.get("BTL", "60"))); h.clearSolver(); h.run()
    st = str(h.getModelStatus()).split(".")[-1]; r["b"] = st
    if h.getInfo().primal_solution_status == 2: return "ok_b"
    return "cut" if st == "kInfeasible" else "unknown"


def nm_(j, nm, f): return f"y{j}" if os.path.exists(f + ".fold") else nm[int(np.loadtxt(f + ".perm", dtype=int, ndmin=1)[j])] if os.path.exists(f + ".perm") else nm[j]


with tempfile.TemporaryDirectory(dir=W) as t: r["res"] = main(t)
print(json.dumps(r, ensure_ascii=False))

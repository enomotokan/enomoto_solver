"""1 回の求解をして、結果を JSON 1 行で標準出力に出す (run.py から子プロセスで呼ぶ)。
python worker.py {ours|exact_lp|exact_nolp} 問題.mps 秒 種

- ours: 当方の既定、1 スレッド (analysis/cpsat_20261202/worker.py の ours をそのまま使う)。
- exact_lp / exact_nolp: Exact (gitlab.com/JoD/exact、b921cd1、CoinUtils と SoPlex つきでビルド) の既定。
  exact_lp は既定の `--lp=0.1` (LP に使う時間の割合)、exact_nolp は `--lp=0`。ほかは既定のまま (`--seed`・`--timeout` だけ渡す)。
  Exact の出力の `c     bounds 上界 >= 下界 @ 秒, 衝突数` 行から暫定解の履歴を取る。上界は内部の整数の目的値 (最小化形) で、
  元の目的値 = 内部の値 / objdenom。objdenom は手元で parsing.cpp に足した 1 行 (`c objdenom ...`、出力だけで求解は変えない) から取る。
  秒は Exact の起動からなので、`c parse time` を引いて読み込みを含まない秒にそろえる。
  終わりの状態は終了コード (30: 最適 (目的あり) / 10: 解あり・未証明 / 20: 解なし / 0: 不明)。
  返った解 (`--print-sol --print-uniform=0` の 列名 値 の行) を元の問題で確かめる (highspy、cpsat の check_viol)。
出力: status・objective・bound・time・first_solution_time・trace [[秒, 値], ...]・viol・obj_check・stats (衝突数など)。"""
import json, re, subprocess, sys, time
from fractions import Fraction
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "cpsat_20261202"))
import worker as cw  # noqa: E402

EXACT = "/home/user/ext/exact/b_lp/Exact"
STAT_KEYS = ["conflicts", "decisions", "propagations", "restarts", "LP calls", "LP pivots", "LP total time", "solve time",
             "conflict analysis time", "propagation time", "LP Farkas constraints", "LP dual constraints", "learned constraints",
             "LP Gomory cuts", "LP learned cuts"]


def exact(mps, tl, seed, lp):
    cmd = [EXACT, str(mps), f"--timeout={tl}", f"--seed={seed}", f"--lp={0.1 if lp else 0}", "--print-sol", "--print-uniform=0", "--format=mps"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=tl + 300)
        out, rc = p.stdout + "\n" + p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), -9
    wall = time.time() - t0
    denom = None; parse_t = 0.0; tr = []; lb_last = None; obj = None; x = {}; stats = {}
    for l in out.splitlines():
        if l.startswith("c objdenom "):
            denom = Fraction(l.split()[2])
        elif l.startswith("c parse time "):
            parse_t = float(l.split()[3])
        elif l.startswith("c     bounds "):
            m = re.match(r"c     bounds (\S+) >= (\S+) @ ([0-9.eE+-]+), (\d+)", l)
            if m:
                lb_last = m.group(2)
                if m.group(1) != "-":
                    tr.append([float(m.group(3)), m.group(1)])
        elif l.startswith("=obj= "):
            obj = float(Fraction(l.split()[1]))
        elif l.startswith("c "):
            for k in STAT_KEYS:
                if l.startswith("c " + k + " ") and l[len(k) + 3:].replace(".", "", 1).replace("e", "", 1).replace("-", "").replace("+", "").isdigit():
                    stats[k] = float(l[len(k) + 3:])
        elif not l.startswith(("=", "s ", "v ", "o ")) and len(l.split()) == 2 and denom is not None:
            a, b = l.split()
            try:
                x[a] = float(Fraction(b))
            except (ValueError, ZeroDivisionError):
                pass
    st = {30: "optimal", 10: "feasible", 20: "infeasible", 0: "unknown"}.get(rc, f"error_{rc}")
    # 内部の値 → 元の値 (内部 / objdenom)。最大化の問題は objdenom が負
    if denom is not None:
        tr = [[max(0.0, t - parse_t), float(Fraction(int(v)) / denom)] for t, v in tr]
    else:
        tr = []
    bound = float(Fraction(int(lb_last)) / denom) if (denom is not None and lb_last is not None) else None
    if bound is not None and denom < 0:
        bound = None  # 最大化では内部の下界が元の上界になる。比べでは使わないので外す
    r = {"status": st, "objective": obj, "bound": bound, "time": max(0.0, wall - parse_t), "wall": wall, "parse_time": parse_t,
         "trace": tr, "first_solution_time": tr[0][0] if tr else None, "stats": stats}
    if st.startswith("error") or (obj is None and st in ("optimal", "feasible")):
        r["tail"] = out[-800:]
    if x:
        import highspy
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps))
        names = [h.getColName(j)[1] for j in range(h.getLp().num_col_)]
        xs = [x.get(nm, 0.0) for nm in names]
        cv = cw.check_viol(mps, xs)
        if cv is not None:
            r["viol"], r["obj_check"] = cv
        r["n_sol_vals"] = len(x)
    if tr and obj is not None:
        tr[-1][1] = obj
    return r


if __name__ == "__main__":
    kind, mps, tl, seed = sys.argv[1], str(Path(sys.argv[2]).resolve()), float(sys.argv[3]), int(sys.argv[4])
    if kind == "ours":
        print(json.dumps(cw.ours(mps, tl, 1, seed)))
    else:
        print(json.dumps(exact(mps, tl, seed, kind == "exact_lp")))

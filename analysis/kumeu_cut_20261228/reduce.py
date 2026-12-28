"""誤答の例を小さくする: python3 reduce.py 作業木 元.mps 先.mps [秒] [列]
目的は距離なので、行を落としても元の解は残り、最適値は変わらない。「EXACT=1 の前処理後の LP が最適値を越える」が残る限り行を減らす (ddmin、4 並列)。列も、行に出ないものを落とす。
列を渡すと、まずその列から行でつながる近さ (段) で行を絞る。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import highspy, numpy as np
SRC, src, dst = map(Path, sys.argv[1:4]); LIM = float(sys.argv[4]) if len(sys.argv) > 4 else 1500; WT = Path(__file__).resolve().parents[2]; T = dst.with_suffix(".tmp"); T.mkdir(exist_ok=True)
obj, rows, cols, rhs, rng, bnd = None, {}, {}, {}, {}, []; sec = None; integ = False; I = set()
for l in open(src):
    if l[:1] not in " \t": sec = l.split()[0]; continue
    t = l.split()
    if not t: continue
    if sec == "ROWS":
        if t[0] == "N": obj = obj or t[1]
        else: rows[t[1]] = t[0]
    elif sec == "COLUMNS":
        if "'MARKER'" in l: integ = "'INTORG'" in l; continue
        c = cols.setdefault(t[0], []); c += [(t[i], t[i + 1]) for i in range(1, len(t) - 1, 2)]; integ and I.add(t[0])
    elif sec in ("RHS", "RANGES"):
        o = len(t) % 2; d = rhs if sec == "RHS" else rng; d.update((t[i], t[i + 1]) for i in range(o, len(t) - 1, 2))
    elif sec == "BOUNDS": bnd.append((l, t[2] if t[0] in ("FR", "MI", "PL", "BV") or len(t) > 3 else t[1]))
def write(keep, f):
    """keep の行だけの問題を書く (列は keep の行に出るものだけ)。返り値は最適値 = 残した列の目的の最小"""
    K = set(keep); use = {c: [(r, v) for r, v in e if r in K] for c, e in cols.items()}; use = {c: e for c, e in use.items() if e}
    with open(f, "w") as g:
        g.write(f"NAME reduced\nROWS\n N  {obj}\n" + "".join(f" {ty}  {r}\n" for r, ty in rows.items() if r in K) + "COLUMNS\n"); m = 0
        for c, e in use.items():
            k = next(v for r, v in cols[c] if r == obj)
            if c in I: g.write(f"    M{m}  'MARKER'  'INTORG'\n")
            g.write(f"    {c}  {obj}  {k}\n" + "".join(f"    {c}  {r}  {v}\n" for r, v in e))
            if c in I: g.write(f"    M{m}  'MARKER'  'INTEND'\n"); m += 1
        g.write("RHS\n" + "".join(f"    RHS  {r}  {v}\n" for r, v in rhs.items() if r in K))
        if any(r in K for r in rng): g.write("RANGES\n" + "".join(f"    RNG  {r}  {v}\n" for r, v in rng.items() if r in K))
        g.write("BOUNDS\n" + "".join(l for l, c in bnd if c in use) + "ENDATA\n")
def lpval(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("solve_relaxation", True); h.setOptionValue("time_limit", 60.0); h.readModel(str(f)); h.run()
    return (h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, h.getLp())
N = [0]
def bad(keep):
    N[0] += 1; f = T / f"r{N[0]}.mps"; pre = f.with_suffix(".pre"); write(keep, f); p2 = f.with_name(f.stem + "_pre.mps")
    env = {k: w for k, w in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(SRC / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_PRECHAIN="0", ENOMOTO_T_COEF_TIGHTEN_EXACT="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(p2), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
    try: z = subprocess.run([sys.executable, str(WT / "analysis/rel240g_20261228/worker.py"), "ours", str(f), "60", "1", "0"], cwd="/", env=env, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired: return False
    try:
        lp = highspy.Highs(); lp.setOptionValue("output_flag", False); lp.readModel(str(f)); q = lp.getLp(); c = np.array(q.col_cost_); opt = float(np.where(c > 0, c * np.array(q.col_lower_), np.where(c < 0, c * np.array(q.col_upper_), 0.0)).sum())
        if p2.exists(): st, v, _ = lpval(p2); return st == "Infeasible" or st == "Optimal" and v > opt + 1e-4
        j = json.loads(z.stdout.splitlines()[-1]); return j["status"] == "infeasible" or j["status"] == "optimal" and j["objective"] > opt + 1e-4
    except Exception: return False  # noqa: BLE001
    finally: [x.unlink(missing_ok=True) for x in (f, p2)]
cur = list(rows); t0 = time.time()
if not bad(cur): sys.exit("元の問題で起こらない")
if len(sys.argv) > 5:
    ro = {}; [ro.setdefault(r, []).append(c) for c, e in cols.items() for r, _ in e if r != obj]; seen, fr = {sys.argv[5]}, {sys.argv[5]}; R = set()
    for hop in range(1, 40):
        R |= {r for c in fr for r, _ in cols[c] if r != obj}; fr = {c for r in R for c in ro.get(r, ())} - seen; seen |= fr; k = [r for r in rows if r in R]; b = bad(k); print("段", hop, len(k), "行", "起こる" if b else "起こらない", flush=True)
        if b: cur = k; write(cur, dst); break
n = 4
with ThreadPoolExecutor(4) as ex:
    while len(cur) > 1 and time.time() - t0 < LIM:
        sz = max(1, len(cur) // n); ch = [cur[i:i + sz] for i in range(0, len(cur), sz)]; hit = None
        for a in range(0, len(ch), 4):
            js = [[r for k, c in enumerate(ch) if k != a + b for r in c] for b in range(min(4, len(ch) - a))]
            hit = next((j for j, ok in zip(js, ex.map(bad, js)) if ok), None)
            if hit or time.time() - t0 > LIM: break
        if hit: cur = hit; n = max(n - 1, 4); write(cur, dst); print(len(cur), "行", round(time.time() - t0), "秒", flush=True)
        elif sz == 1: break
        else: n = min(n * 2, len(cur))
write(cur, dst); print("終わり", len(cur), "行", N[0], "回", flush=True)

"""罰金の列を持つ問題の数え: python3 scan.py [分=60] → scan.jsonl (続きから)。3 本並列。
対象: coll2017 (372 問、coll2017_20261219 の def) と benchmark 240 (rel240f_20261223 の def) のうち、600 秒の 1T か 4T の目的値が
既知の最良から 0.5% を超えて悪い問題 (解なしも含む)。
罰金の列 = 費用が悪い向き (最小化で正)、下限が有限、上げることがどの制約も破らない (目的の写しの行は除く) 列。根の LP で下限に
張り付くもの (LP が「払わなくてよい」と言うもの) を数え、その費用の大きさを LP の値・当方の目的値の悪さと比べる。
near = 1 単位の費用がその列だけで目的値の悪さ (当方 − 最良) の 1% 以上のもの。"""
import atexit, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); ARG = sys.argv[1:]; sys.argv[1:] = ARG[:1] or ["60"]
CODE = r'''
import sys, json, highspy, numpy as np
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
bad = float(sys.argv[2]); sg = -1.0 if "Max" in str(lp.sense_) else 1.0
c = sg * np.array(lp.col_cost_); lo = np.array(lp.col_lower_); up = np.array(lp.col_upper_); rl = np.array(lp.row_lower_); ru = np.array(lp.row_upper_)
I = np.array([int(t) == 1 for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
a = lp.a_matrix_; st = np.array(a.start_); ind = np.array(a.index_); val = np.array(a.value_); maj = np.repeat(np.arange(len(st) - 1), np.diff(st))
R_, C_ = (ind, maj) if "Col" in str(a.format_) else (maj, ind)
# 目的の写しの行 (費用と同じ列をちょうど持つ行) を除く
nzc = int((c != 0).sum()); keep = np.ones(m, bool); ln = np.bincount(R_, minlength=m)
for i in np.where(ln == nzc)[0]:
    w = np.where(R_ == i)[0]; j, v = C_[w], val[w]
    if (c[j] != 0).all() and np.ptp(v / c[j]) <= 1e-6 * abs(v[0] / c[j[0]]): keep[i] = False
w = keep[R_]; R_, C_, val = R_[w], C_[w], val[w]; hurt = np.zeros(n, bool); k = np.bincount(C_, minlength=n)
x = ((val > 0) & np.isfinite(ru[R_])) | ((val < 0) & np.isfinite(rl[R_]))
hurt[C_[x]] = True
# 等式の行の緩め (trento1 の S22002 など): 行が 1 本だけの列は、上げても別の列で吸えるので緩めと数える
e = rl[R_] == ru[R_]; ine = np.zeros(n, bool); ine[C_[x & ~e]] = True
one = (k == 1) & (c > 0) & ~ine; pen = (c > 0) & np.isfinite(lo) & (~hurt | one)
h.setOptionValue("time_limit", 120.0); h.setOptionValue("threads", 1)
h.setOptionValue("solve_relaxation", True); h.run(); st = h.modelStatusToString(h.getModelStatus()); r = dict(n=n, m=m, status=st, pen=int(pen.sum()), pen_cont=int((pen & ~I).sum()))
if st == "Optimal":
    xs = np.array(h.getSolution().col_value); at = pen & (xs <= lo + 1e-7); r["lp"] = h.getInfo().objective_function_value
    r.update(at=int(at.sum()), at_cont=int((at & ~I).sum()), at_genint=int((at & I & (up - lo > 1.5)).sum()))
    if bad > 0: nr = at & (c >= 0.01 * bad); r.update(near=int(nr.sum()), near_cont=int((nr & ~I).sum()), near_genint=int((nr & I & (up - lo > 1.5)).sum()), near_one=int((nr & (k <= 1)).sum()))
    r["pos_cost"] = int((c > 0).sum()); q = np.unique(np.round(c[at], 6)); r["costs"] = [float(v) for v in (q if len(q) < 9 else np.percentile(q, [0, 25, 50, 75, 100]))]
print("RES " + json.dumps(r))
'''
def targets():
    A = D.parent; S = {}
    for l in open(A / "coll2017_20261219/raw/miplib2017-v38.solu"):
        x = l.split()
        if x and x[0] in ("=opt=", "=best="): S[x[1]] = float(x[2])
    R = {}
    for d, tag in (("coll2017_20261219", "coll"), ("rel240f_20261223", "m240")):
        for f in sorted((A / d).glob("res_s*.jsonl")):
            for r in map(json.loads, open(f)):
                w, t = r["cfg"].rsplit("_", 1)
                if r["seed"] == 1 and w in ("def", "highs"): R.setdefault((r["problem"], tag), {})[r["cfg"]] = (r["result"].get("status"), r["result"].get("objective"), r["result"].get("time"))
    T = []
    for (p, tag), v in R.items():
        o = S.get(p)
        if o is None: continue
        g = {k: (abs(z[1] - o) / max(1, abs(o), abs(z[1])) if z[1] is not None and abs(z[1]) < 1e30 else None) for k, z in v.items()}
        if any(k.startswith("def") and v[k][0] == "time_limit" and (g[k] is None or g[k] > 0.005) for k in v):
            b = [abs(v[k][1] - o) for k in v if k.startswith("def") and g[k] is not None]; T.append(dict(problem=p, set=tag, best=o, gap={k: None if x is None else round(x, 4) for k, x in g.items()}, bad=max(b, default=0)))
    return T
if __name__ == "__main__":
    T = targets()
    if ARG[1:] == ["list"]: print(len(T), {s: sum(t["set"] == s for t in T) for s in ("coll", "m240")}); sys.exit()
    import vbcount as V
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow pen scan\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    O = D / "scan.jsonl"; done = {json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
    def job(t):
        if time.time() - V.T0 > V.MIN * 60: return
        try:
            m, tmp = V.fetch(t["problem"]); q = subprocess.run([sys.executable, "-c", CODE, str(m), str(t["bad"])], capture_output=True, text=True, timeout=600, env=dict(os.environ, OPENBLAS_NUM_THREADS="1"), cwd="/")
            t["r"] = next((json.loads(l[4:]) for l in q.stdout.splitlines() if l.startswith("RES ")), {"status": "crash", "err": q.stderr[-200:]})
            if tmp: m.unlink(missing_ok=True)
        except Exception as e: t["r"] = {"status": repr(e)[:150]}
        with V.LOCK: open(O, "a").write(json.dumps(t) + "\n"); print(time.strftime("%H:%M:%S"), t["problem"], t["r"], flush=True)
    with ThreadPoolExecutor(3) as ex: list(ex.map(job, [t for t in T if t["problem"] not in done and (len(ARG) < 2 or t["problem"] in ARG[1:])]))
    print("rest", len(T) - len({json.loads(l)["problem"] for l in open(O)}))

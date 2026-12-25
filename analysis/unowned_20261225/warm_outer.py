"""サブ MIP の根・研磨に、親の最適基底を「固定列を基底から外さずに」渡したら反復がどれだけ減るかの、外の LP の実験 (HiGHS の双対単体、1T)。
python3 warm_outer.py <問題> <出力.jsonl> [暫定解のファイル (元の列の順に 1 行 1 値)]
HiGHS の前処理の後の MIP の LP 緩和を親とし、整数列を固定した子を 4 通りの出発で解く:
  cold = スラックの基底、keep = 親の最適基底のまま (固定列も残す)、
  out  = 当方の渡し方 (固定した列を基底から外し、足りない分を行 0, 1, 2, … のスラックで埋める)、
  best = 固定した列を外し、空きをスラック (B^-1 の外す行で係数の一番大きい行) で埋める (特異にならない)
子: rens = 親の LP の値が整数の列だけ固定、dive<k>_<r> = 潜りで見つけた解に k 割の整数列を固定 (乱数 r)、full = 全部固定 (研磨の形)。
限り: カットの行・子の前処理は入っていない。反復は HiGHS のもの。"""
import json, sys, time
import numpy as np, highspy
from pathlib import Path
CACHE = Path(__file__).resolve().parents[2] / ".miplib_cache"
p, out = sys.argv[1], sys.argv[2]
def new():
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); return h
h0 = new(); assert h0.readModel(str(CACHE / f"{p}.mps")) != highspy.HighsStatus.kError
h0.presolve(); lp = h0.getPresolvedLp(); n, m = lp.num_col_, lp.num_row_
isint = np.array([t != highspy.HighsVarType.kContinuous for t in lp.integrality_], bool); J = np.flatnonzero(isint)
lo0, up0 = np.array(lp.col_lower_), np.array(lp.col_upper_); lp.integrality_ = []
def run(h, tl=300):
    h.setOptionValue("presolve", "off"); h.setOptionValue("solver", "simplex"); h.setOptionValue("time_limit", h.getRunTime() + tl); t = time.time(); h.run()
    return h.getInfo().simplex_iteration_count, round(time.time() - t, 3), h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value
B = highspy.HighsBasisStatus
h = new(); h.passModel(lp); root = run(h); bas = h.getBasis(); x = np.array(h.getSolution().col_value)
cs, rs = list(bas.col_status), list(bas.row_status)
def emit(**k):
    k = dict(problem=p, m=m, n=n, nint=len(J), **k); print(json.dumps(k), flush=True); open(out, "a").write(json.dumps(k) + "\n")
emit(child="root", start="cold", iters=root[0], sec=root[1], status=root[2], obj=root[3])
def dive():
    """端数の一番小さい整数列から丸めて固定する潜り。行き詰まったら反対側"""
    g = new(); g.passModel(lp); g.setBasis(bas); run(g); lo, up = lo0.copy(), up0.copy()
    for _ in range(4 * len(J)):
        y = np.array(g.getSolution().col_value)[J]; f = np.abs(y - np.round(y)); free = lo[J] < up[J]
        if not (f > 1e-6).any(): return np.round(np.array(g.getSolution().col_value))
        c = np.flatnonzero(free & (f > 1e-6)); j = c[np.argmin(f[c])]; v = np.round(y[j]); q = J[j]
        for a, b in ((v, v), (lo[q], v - 1) if y[j] < v else (v + 1, up[q])):
            if a > b or a < lo[q] or b > up[q]: continue
            g.changeColBounds(int(q), a, b); r = run(g)
            if r[2] == "Optimal": lo[q], up[q] = a, b; break
        else: return None
    return None
ch = {}; near = np.abs(x[J] - np.round(x[J])) <= 1e-6; ch["rens"] = (J[near], np.round(x[J[near]]))
s = dive()
if s is not None:
    ch["full"] = (J, s[J])
    for k in (5, 8):
        for r in range(2):
            q = np.sort(np.random.default_rng(10 * k + r).choice(J, len(J) * k // 10, replace=False)); ch[f"dive{k}_{r}"] = (q, s[q])
else: print("dive: no solution", flush=True)
def binv_rows(q):
    """外す基底列ごとに、B^-1 のその行で |係数| の一番大きい行を順に選ぶ (入れ替えるたびに基底を渡し直す)"""
    g = new(); g.passModel(lp); c2, r2 = list(cs), list(rs)
    for j in q:
        if c2[j] != B.kBasic: continue
        b = highspy.HighsBasis(); b.col_status, b.row_status, b.valid = c2, r2, True; g.setBasis(b)
        g.setOptionValue("simplex_iteration_limit", 0); g.run(); bv = np.array(g.getBasicVariables()[1]); w = np.flatnonzero(bv == j)
        if not len(w): return None
        a = np.abs(np.array(g.getBasisInverseRow(int(w[0]))[1])); a[[i for i in range(m) if r2[i] == B.kBasic]] = 0; i = int(np.argmax(a))
        if a[i] < 1e-7: return None
        c2[j] = B.kLower; r2[i] = B.kBasic
    return c2, r2
for name, (q, v) in ch.items():
    q = [int(j) for j in q]; nb = sum(cs[j] == B.kBasic for j in q)
    for st in ("keep", "best", "out", "cold"):
        g = new(); g.passModel(lp)
        for j, a in zip(q, v): g.changeColBounds(j, float(a), float(a))
        b = highspy.HighsBasis(); c2, r2 = list(cs), list(rs)
        if st == "out":
            k = 0
            for j in q:
                if c2[j] == B.kBasic: c2[j] = B.kLower; k += 1
            for i in range(m):
                if k == 0: break
                if r2[i] != B.kBasic: r2[i] = B.kBasic; k -= 1
        elif st == "best":
            t = binv_rows(q)
            if t is None: emit(child=name, start=st, fixed=len(q), fixed_basic=nb, status="no pivot"); continue
            c2, r2 = t
        if st != "cold":
            b.col_status, b.row_status, b.valid = c2, r2, True; ok = str(g.setBasis(b))
        r = run(g); emit(child=name, start=st, fixed=len(q), fixed_basic=nb, iters=r[0], sec=r[1], status=r[2], obj=r[3])

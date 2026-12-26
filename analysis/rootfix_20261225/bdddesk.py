"""机上: HiGHS の computeBasicDegenerateDuals と同じ 1 歩の比 θ (境界に張り付いた基底の整数列に付けられる被約費用) で固定できる列を数える。
python3 bdddesk.py 問題 dump のディレクトリ U [試す列の数] [秒]。dualdesk.py と同じ LP・同じ頂点 (HiGHS の単体法)。"""
import glob, re, sys, time
import numpy as np, highspy
np.seterr(all="ignore")
p, d, U = sys.argv[1], sys.argv[2], float(sys.argv[3]); NC = int(sys.argv[4]) if len(sys.argv) > 4 else 2000; TL = float(sys.argv[5]) if len(sys.argv) > 5 else 120
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); return h
f = sorted(glob.glob(f"{d}/cutlp_r*.mps"), key=lambda f: int(re.search(r"cutlp_r(\d+)", f)[1]))[-1]
h = load(f); q = load(f"{d}/pre.mps").getLp(); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
integ = np.array([int(x) for x in q.integrality_]) == 1; off = float(q.offset_)
A = lp.a_matrix_; val = np.array(A.value_); idx = np.array(A.index_); st = np.array(A.start_); col = np.repeat(np.arange(n), np.diff(st))
o = np.argsort(idx, kind="stable"); rval, rcol = val[o], col[o]; rst = np.concatenate([[0], np.cumsum(np.bincount(idx, minlength=m))])
lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
h.setOptionValue("solver", "simplex"); h.run(); s = h.getSolution(); x, act = np.array(s.col_value), np.array(s.row_value); cd, rd = np.array(s.col_dual), np.array(s.row_dual)
g = U - off - h.getInfo().objective_function_value; T = 1e-6; w = up - lo; free = integ & (w > 0.5) & np.isfinite(w)
r = h.getBasicVariables(); bv = np.array(r[1] if isinstance(r, tuple) else r)
pos = {int(v): i for i, v in enumerate(bv) if v >= 0}
base = free & (np.abs(cd) * w > g); B = [j for j in pos if free[j] and (x[j] <= lo[j] + T or x[j] >= up[j] - T)]
rng = np.random.default_rng(1); S = list(rng.permutation(B))[:NC]; t = time.time(); k = fix = zero = 0
for j in S:
    if time.time() - t > TL: break
    k += 1; sg = 1.0 if x[j] - lo[j] < up[j] - x[j] else -1.0
    e = h.getBasisInverseRow(pos[int(j)]); e = np.array(e[1] if isinstance(e, tuple) else e); th = np.inf
    I = np.where(np.abs(e) > 1e-11)[0]; v = -sg * e[I]; ne = rl[I] != ru[I]
    a = ne & (v > 0) & (act[I] - rl[I] > T); b = ne & (v < 0) & (ru[I] - act[I] > T)
    z = a | b
    if z.any(): th = min(th, (-rd[I][z] / v[z]).min())
    if th * w[j] > g and len(I):
        J = np.concatenate([np.arange(rst[i], rst[i + 1]) for i in I]); ap = np.bincount(rcol[J], rval[J] * np.repeat(e[I], rst[I + 1] - rst[I]), n); ap[j] = 0
        v = sg * ap; ne = lo != up; z = ne & (((v > 1e-9) & (x - lo > T)) | ((v < -1e-9) & (up - x > T)))
        if z.any(): th = min(th, (-cd[z] / v[z]).min())
    fix += th * w[j] > g; zero += th <= 1e-9
print(f"{p}: 頂点の被約費用で固定 {int(base.sum())} / 自由な整数列 {int(free.sum())}。境界に張り付いた基底の整数列 {len(B)} のうち {k} 列を見て θ で固定 {fix} (θ=0 が {zero}) → 見積もり +{fix/max(1,k)*len(B):.0f} 列  ({time.time()-t:.1f}s)", flush=True)

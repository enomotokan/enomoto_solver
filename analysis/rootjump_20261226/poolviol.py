"""根のループの最後の LP の解で、プールのカットのどれが破られているか。破られたものを足して解き直すのをくり返す。
python3 poolviol.py 最後のLP.mps プール.mps 元の行の数 [1回に足す本数の上限]"""
import highspy, sys, time, numpy as np
def load(f):
    h = highspy.Highs(); h.silent(); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 600.0); h.readModel(f); n = h.getNumCol(); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n)); return h
def rows(h):
    lp = h.getLp(); a = lp.a_matrix_; m = h.getNumRow(); st, ix, v = np.array(a.start_), np.array(a.index_), np.array(a.value_); maj = np.repeat(np.arange(len(st) - 1), np.diff(st))
    r, c = (ix, maj) if a.format_ == highspy.MatrixFormat.kColwise else (maj, ix); o = np.lexsort((c, r)); r, c, v = r[o], c[o], v[o]; return np.searchsorted(r, np.arange(m + 1)), c, v, np.array(lp.row_upper_), m
L, P = load(sys.argv[1]), load(sys.argv[2]); m0 = int(sys.argv[3]); lim = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
assert L.getNumCol() == P.getNumCol()
cl, cp = np.array(L.getLp().col_cost_), np.array(P.getLp().col_cost_); print("費用の列の並びの違い", int((abs(cl - cp) > 1e-9).sum()))
pl, cL, vL, uL, mL = rows(L); pp, cP, vP, uP, mP = rows(P)
key = lambda p, c, v, u, i: (c[p[i]:p[i + 1]].tobytes(), np.round(v[p[i]:p[i + 1]], 9).tobytes(), round(float(u[i]), 7))
inlp = {key(pl, cL, vL, uL, i) for i in range(m0, mL)}; out = np.array([key(pp, cP, vP, uP, i) not in inlp for i in range(m0, mP)]); print("LP のカット", mL - m0, "プール", mP - m0, "プールにあって最後の LP にない", int(out.sum()))
nrm = np.array([np.sqrt((vP[pp[i]:pp[i + 1]] ** 2).sum()) for i in range(m0, mP)]); added = np.zeros(mP - m0, bool)
for k in range(60):
    t = time.time(); L.run(); obj = L.getInfo().objective_function_value; x = np.array(L.getSolution().col_value)
    act = np.add.reduceat(np.append(vP * x[cP], 0.0), pp[m0:mP]); viol = act - uP[m0:mP]; bad = viol > 1e-6 * (1 + abs(uP[m0:mP])); eff = viol / nrm
    if k < 6 or k % 5 == 0 or not (bad & ~added).any(): print(f"{k}回 目的値 {obj:.3f} 破られたプールのカット {int(bad.sum())} (うち LP になかったもの {int((bad & out).sum())}) 効き目の最大 {eff.max():.4f} 中央 {np.median(eff[bad]) if bad.any() else 0:.4f} {time.time()-t:.1f}s", flush=True)
    c = np.nonzero(bad & ~added)[0]
    if not len(c): break
    c = c[np.argsort(-eff[c])][:lim]; added[c] = True
    for i in c: j = i + m0; L.addRow(-1e30, float(uP[j]), int(pp[j + 1] - pp[j]), cP[pp[j]:pp[j + 1]].astype(np.int32), vP[pp[j]:pp[j + 1]])
print("足した本数", int(added.sum()))

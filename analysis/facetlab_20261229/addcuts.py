"""balloop の輪で出たカットを行として足した問題を書く: python3 addcuts.py 置き場 balc.so 出力先 秒 問題...  → 出力先/問題.base.mps・問題.bal.mps (前処理の後の問題。違いはカットの行だけ)"""
import sys, ctypes as C, time
from balloop import *
root, so, out, tl = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
for name in sys.argv[5:]:
    s = Inst(root, name); lib = C.CDLL(so); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(s.pre + "_lp.mps"); h.run(); t0 = time.time(); K = {}
    while time.time() - t0 < tl:
        x = np.clip(np.array(h.getSolution().col_value), s.lb, s.ub); L, _ = sep(lib, s, x, 0, tl); n0 = len(K)
        for c, v, u, i in L:
            k = (i, tuple(np.sort(c).tolist()))
            if k not in K: K[k] = (h.getNumRow(), c, v, u); h.addRow(-INF, u, len(c), c, v)
        if len(K) == n0: break
        h.run()
    d = np.array(h.getSolution().row_dual); use = [q for q in K.values() if abs(d[q[0]]) > 1e-9]; print(name, "カット", len(K), "効いている", len(use), "LP", h.getInfo().objective_function_value + s.h.getLp().offset_)
    s.h.writeModel(f"{out}/{name}.base.mps")
    for _, c, v, u in K.values(): s.h.addRow(-INF, u, len(c), c, v)
    s.h.writeModel(f"{out}/{name}.bal.mps")

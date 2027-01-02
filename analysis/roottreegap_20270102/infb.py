"""打ち切り値の伝播で有限になる列の数 (22 問): python3 infb.py <一時の置き場> → infb.md。元の問題に「目的 <= 最適値」を足し、行の活動の伝播 (bndprop.py) だけで締める。"""
import subprocess, sys
import highspy, numpy as np
from common import *
o = ["打ち切り値 (最適値) を行の伝播に通したとき、上下限のどちらかが無限の列がいくつ残るか (元の問題、前処理なし)", "", "| 問題 | 整数列 | 無限の整数列 前 → 後 | 連続列 | 無限の連続列 前 → 後 |", "|---|---|---|---|---|"]
for p in B + C:
    f = MAIN / ".miplib_cache" / f"{p}.mps"; q = Path(sys.argv[1]) / f"ib_{p}.mps"; subprocess.run([sys.executable, str(D / "bndprop.py"), str(f), repr(OPT[p] + 1e-6 * max(1, abs(OPT[p]))), str(q), "all"], capture_output=True); R = []
    for g in (f, q):
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(g)); lp = h.getLp(); I = np.array([int(t) for t in lp.integrality_]) == 1; w = (np.array(lp.col_lower_) < -1e20) | (np.array(lp.col_upper_) > 1e20); R += [(w & I).sum(), (w & ~I).sum(), I.sum(), (~I).sum()]
    o.append(f"| {short(p)} | {R[2]} | {R[0]} → {R[4]} | {R[3]} | {R[1]} → {R[5]} |"); q.unlink(); print(o[-1], flush=True)
(D / "infb.md").write_text("\n".join(o) + "\n")

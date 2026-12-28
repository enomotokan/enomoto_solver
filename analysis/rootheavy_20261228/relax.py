"""段 dump の MPS から整数の印を外して <置き場>_lp/ に書く (lpours.py は印があると MIP として解くため)。python3 relax.py <置き場>
読み直した列・行の数、非零、境界・費用・右辺が元と一致するかも見る。"""
import sys, highspy, numpy as np
from pathlib import Path
d = Path(sys.argv[1]); o = Path(str(d) + "_lp"); o.mkdir(exist_ok=True)
def rd(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); return h, h.getLp()
for f in sorted(d.glob("*.mps")):
    h, a = rd(f); k = sum(int(v) != 0 for v in a.integrality_); a.integrality_ = []; h.passModel(a); h.writeModel(str(o / f.name))
    _, b = rd(o / f.name); ok = (a.num_col_, a.num_row_) == (b.num_col_, b.num_row_) and len(b.integrality_) == 0
    for x in ("col_lower_", "col_upper_", "col_cost_", "row_lower_", "row_upper_"): ok &= bool(np.allclose(getattr(a, x), getattr(b, x), rtol=1e-12, atol=0))
    ok &= len(a.a_matrix_.value_) == len(b.a_matrix_.value_)
    print(f.name, "整数列", k, "列", a.num_col_, "行", a.num_row_, "非零", len(a.a_matrix_.value_), "一致" if ok else "不一致", flush=True); assert ok

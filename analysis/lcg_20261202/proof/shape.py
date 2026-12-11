"""目的の形: python shape.py 問題 ... → shape.json。元の問題 (MPS) を HiGHS で読み、目的の向き・目的の非零の数・係数の絶対値の種類の数・
係数がみな整数か・目的の列と全体の列の 0-1・一般の整数・連続の割合を数える。"""
import json, sys
from pathlib import Path
import highspy
WT = Path(__file__).resolve().parents[3]
out = {}
for n in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(WT / ".miplib_cache" / f"{n}.mps"))
    lp = h.getLp(); c = list(lp.col_cost_); lo, up = list(lp.col_lower_), list(lp.col_upper_)
    integ = list(lp.integrality_) if len(lp.integrality_) else [highspy.HighsVarType.kContinuous] * lp.num_col_
    def kind(j):
        if integ[j] == highspy.HighsVarType.kContinuous: return "cont"
        return "bin" if lo[j] >= 0 and up[j] <= 1 else "int"
    obj = [j for j in range(lp.num_col_) if c[j] != 0]
    cnt = lambda js: {k: sum(kind(j) == k for j in js) for k in ("bin", "int", "cont")}
    vals = {round(abs(c[j]), 9) for j in obj}
    out[n] = {"sense": "max" if lp.sense_ == highspy.ObjSense.kMaximize else "min", "n": lp.num_col_, "m": lp.num_row_, "obj_nz": len(obj), "obj_distinct": len(vals),
              "obj_all_int_coef": all(abs(c[j] - round(c[j])) < 1e-9 for j in obj), "obj_cols": cnt(obj), "all_cols": cnt(range(lp.num_col_))}
    print(n, out[n], flush=True)
json.dump(out, open(Path(__file__).parent / "shape.json", "w"), indent=1)

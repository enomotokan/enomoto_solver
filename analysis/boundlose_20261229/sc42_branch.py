"""supportcase42 の分枝の選びの確かめ: 根の LP の分数の整数列を両側の LP (双対単体法) で解き、両側とも下界が上がる列があるかを数える。
python3 sc42_branch.py 並び [秒=60]  → 1 行の JSON。highspy 1.16.1、1T。カット・前処理なし (この問題は当方・HiGHS とも根のカットで動かない)。"""
import json, random, sys, time
from pathlib import Path
import highspy
q = int(sys.argv[1]); TL = float(sys.argv[2]) if len(sys.argv) > 2 else 60
CA = Path(__file__).resolve().parents[2] / ".miplib_cache"; h = highspy.Highs()
for k, v in dict(output_flag=False, threads=1, solver="simplex", presolve="off").items(): h.setOptionValue(k, v)
h.readModel(str(CA / (f"supportcase42__q{q}.mps" if q else "supportcase42.mps"))); lp = h.getLp()
I = [j for j, t in enumerate(lp.integrality_) if t == highspy.HighsVarType.kInteger]; L, U = list(lp.col_lower_), list(lp.col_upper_)
for j in I: h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
t0 = time.time(); h.run(); z = h.getInfo().objective_function_value; troot = time.time() - t0
x = h.getSolution().col_value; F = [j for j in I if 1e-6 < x[j] % 1 < 1 - 1e-6]; B = h.getBasis(); random.Random(q).shuffle(F); R = []
def side(j, l, u):
    h.changeColBounds(j, l, u); h.setBasis(B); h.run(); s = h.getModelStatus(); v = h.getInfo().objective_function_value
    h.changeColBounds(j, L[j], U[j]); return float("inf") if s == highspy.HighsModelStatus.kInfeasible else v - z if s == highspy.HighsModelStatus.kOptimal else None
t1 = time.time()
for j in F:
    if time.time() - t1 > TL: break
    f = x[j] // 1; R.append((side(j, L[j], f), side(j, f + 1, U[j]), x[j]))
ok = [r for r in R if None not in r[:2]]; both = sorted((min(r[:2]) for r in ok), reverse=True)
print(json.dumps(dict(q=q, root=z, root_s=round(troot, 1), frac=len(F), tried=len(R), both_up=sum(v > 1e-6 for v in both), one_up=sum(max(r[:2]) > 1e-6 >= min(r[:2]) for r in ok), best_min=both[:5], best_max=sorted((max(r[:2]) for r in ok), reverse=True)[:5])))

"""手 A の置き換えの形: 値ごとの行を足し、元の定義の行 (I = Σ a x) を消す。I がほかの行にも目的にも出ず、境界が組の値の範囲で必ず満たされるなら列 I も消える (空の列は前処理が落とす)。
python3 coderep.py 問題 出力.mps"""
import sys
from codeeq import *
p, out = sys.argv[1:3]; h = load(p); a, rows, cnt, _ = scan(h); R = rows_of(a); add(h, [r for r in rows if r[0] == "eq2"])
B = (a["integ"] == 1) & (a["lb"] > -1e-9) & (a["ub"] < 1 + 1e-9); D = collections.defaultdict(list); other = collections.Counter()
for i, (c, v) in enumerate(R):
    nb = c[~B[c]]
    if len(nb) == 1 and a["rl"][i] == a["ru"][i] and len(c) > 2: D[int(nb[0])].append(i)
    else: other.update(nb.tolist())
D = {I: z for I, z in D.items() if len(z) > 1}; lp = h.getLp(); cost = np.array(lp.col_cost_); ok = []; one = 0
for I, z in D.items():
    vs = [np.append(-v[c != I] / v[c == I][0] + a["rl"][i] / v[c == I][0], a["rl"][i] / v[c == I][0]) for i in z for c, v in [R[i]]]
    one += all(len(np.unique(np.round(x, 9))) == len(x) for x in vs); inb = any(x.min() >= a["lb"][I] - 1e-9 and x.max() <= a["ub"][I] + 1e-9 for x in vs)
    if not other[I] and cost[I] == 0 and inb: ok.append(I)
de = sorted(i for I in ok for i in D[I]); h.deleteRows(len(de), np.array(de, dtype=np.int32)); h.writeModel(out)
print(p, "足した行", cnt["eq2_rows"], "非零", cnt["eq2_nz"], "I", len(D), "消せる I", len(ok), "ほかに出る", sum(other[I] > 0 for I in D), "目的つき", sum(cost[I] != 0 for I in D), "値がすべて違う I", one, "消した行", len(de), "列", h.getNumCol(), "行", h.getNumRow(), "非零", h.getNumNz(), "LP", lpval(h, threads=1)[:3], "元の非零", len(a["v"]))

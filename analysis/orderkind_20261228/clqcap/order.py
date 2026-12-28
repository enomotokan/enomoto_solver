"""上限の中で延長する行の順を変えたときの根の LP の値を模す (nursesched-sprint-hidden09)。延長した形は行ごとにグラフだけで決まる (順に依らない) ので、
延長の前の問題 A と、上限なしで全部延長した問題 B の行を選んで組み合わせる。python3 order.py A.mps B.mps"""
import random, sys, highspy, numpy as np
def rd(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); return h, h.getLp()
def rows(lp):
    n = lp.num_row_; R = [{} for _ in range(n)]; st, ix, v = list(lp.a_matrix_.start_), list(lp.a_matrix_.index_), list(lp.a_matrix_.value_)
    for j in range(lp.num_col_):
        for k in range(st[j], st[j + 1]): R[ix[k]][j] = v[k]
    return R
ha, A = rd(sys.argv[1]); hb, B = rd(sys.argv[2]); RA, RB = rows(A), rows(B); assert len(RA) == len(RB); alo, aup, blo, bup = (list(x) for x in (A.row_lower_, A.row_upper_, B.row_lower_, B.row_upper_))
ext = [i for i in range(len(RA)) if RA[i] != RB[i]]; assert all(set(RA[i]) <= set(RB[i]) for i in ext); add = {i: len(RB[i]) - len(RA[i]) for i in ext}; cap = sum(map(len, RA))
def solve(sel):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("solve_relaxation", True); h.passModel(A)
    if sel:
        h.addRows(len(sel), np.array([blo[i] for i in sel], float), np.array([bup[i] for i in sel], float), sum(len(RB[i]) for i in sel), np.cumsum([0] + [len(RB[i]) for i in sel[:-1]]).astype(np.int32), np.array([j for i in sel for j in RB[i]], np.int32), np.array([v for i in sel for v in RB[i].values()], float))
    h.run(); s = h.getSolution(); return h.getInfo().objective_function_value, np.array(s.col_value), np.array(s.row_dual)
z0, x0, y0 = solve([]); viol = {i: max(sum(v * x0[j] for j, v in RB[i].items()) - bup[i], blo[i] - sum(v * x0[j] for j, v in RB[i].items())) for i in ext}
print("延長できる行", len(ext), "足す非零の合計", sum(add.values()), "上限", cap, "延長なし", round(z0, 4), "全部", round(solve(ext)[0], 4), "x0 で破れる行", sum(v > 1e-6 for v in viol.values()))
def take(o):
    s = 0; r = []
    for i in o:
        if s >= cap: break
        r.append(i); s += add[i]
    return r
O = {"番号の順 (今)": ext, "番号の逆順": ext[::-1], "足す数の少ない順": sorted(ext, key=lambda i: add[i]), "足す数の多い順": sorted(ext, key=lambda i: -add[i]), "元の行の短い順": sorted(ext, key=lambda i: len(RA[i])), "元の行の長い順": sorted(ext, key=lambda i: -len(RA[i])), "破れの大きい順": sorted(ext, key=lambda i: -viol[i]), "破れ ÷ 足す数": sorted(ext, key=lambda i: -viol[i] / add[i]), "双対の大きい順": sorted(ext, key=lambda i: -abs(y0[i]))}
for k in range(3): O[f"乱数 {k}"] = random.Random(k).sample(ext, len(ext))
for k, o in O.items():
    r = take(o); print(k, "延長", len(r), "足した", sum(add[i] for i in r), "LP", round(solve(r)[0], 4), flush=True)
print("元の行の長さの分布", sorted({len(RA[i]) for i in ext}), "足す数", min(add.values()), max(add.values()))

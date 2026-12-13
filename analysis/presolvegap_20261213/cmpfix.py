# HiGHS の前処理の整数列の固定と、当方の前処理の後の境界 (ENOMOTO_MIP_DIAG_PREDUMP の C 行) を比べ、
# 元の LP に「当方の境界」「HiGHS の固定」「両方」を入れた LP の値を出す
import highspy, sys, random
p, off, dump = sys.argv[1], int(sys.argv[2]), sys.argv[3]
def load():
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.readModel(f'.miplib_cache/{p}.mps'); return h
h = load(); lp = h.getLp(); n = lp.num_col_; names = list(lp.col_names_); it = [int(t) != 0 for t in lp.integrality_]
h.setOptionValue('presolve_rule_off', off); h.presolve(); q = h.getPresolvedLp(); keep = set(q.col_names_)
pts = []
for seed in (1, 2):
    random.seed(seed); s = highspy.HighsSolution(); s.col_value = [random.random() for _ in range(q.num_col_)]
    s.row_value = [0.0] * q.num_row_; s.value_valid = True; s.dual_valid = False; h.postsolve(s); pts.append(list(h.getSolution().col_value))
hfix = {j: pts[0][j] for j in range(n) if names[j] not in keep and it[j] and abs(pts[0][j] - pts[1][j]) < 1e-9}
ob = {}
for l in open(dump):
    t = l.split()
    if t[0] == 'C' and t[5] != '0': ob[int(t[1])] = (float(t[4]), float(t[5]))
ofix = {j: lo for j, (lo, up) in ob.items() if it[j] and lo == up}
both = [j for j in hfix if j in ofix]; conflict = [j for j in both if abs(hfix[j] - ofix[j]) > 1e-9]
print(p, 'HiGHS int fixings', len(hfix), 'ours', len(ofix), 'both', len(both), 'value conflicts', len(conflict), 'HiGHS only', len(hfix) - len(both))
def lpval(bnds):
    g = load(); g.setOptionValue('presolve', 'off'); g.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    for j, (lo, up) in bnds.items(): g.changeColBounds(j, max(lo, lp.col_lower_[j]), min(up, lp.col_upper_[j]))
    g.run(); return g.getInfo().objective_function_value
oursb = {j: b for j, b in ob.items()}
hb = {j: (v, v) for j, v in hfix.items()}
print('LP ours bounds', lpval(oursb), 'HiGHS fixings', lpval(hb), 'ours + HiGHS', lpval({**oursb, **hb}))
import json; json.dump({'honly': [[names[j], hfix[j]] for j in hfix if j not in ofix]}, open(dump + '.honly.json', 'w'))

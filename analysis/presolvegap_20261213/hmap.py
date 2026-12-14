# HiGHS の前処理 (presolve_rule_off を指定) で消えた 0-1 列が、固定か (定数)、残った列との同値・補の置き換えかを、
# 前処理後の空間の乱数の点 2 つを後処理で戻して調べる。そのうえで、固定だけ・同値だけを元の LP に足した LP の値を出す
import highspy, sys, random
p = sys.argv[1]; off = int(sys.argv[2])
def load():
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.readModel(f'.miplib_cache/{p}.mps'); return h
h = load(); lp = h.getLp(); n = lp.num_col_; names = list(lp.col_names_)
it = [int(t) != 0 for t in lp.integrality_]; lo = list(lp.col_lower_); up = list(lp.col_upper_)
h.setOptionValue('presolve_rule_off', off); h.presolve(); q = h.getPresolvedLp()
qn = list(q.col_names_); keep = {s: i for i, s in enumerate(qn)}
pts = []
for seed in (1, 2, 3):
    random.seed(seed)
    s = highspy.HighsSolution(); s.col_value = [random.random() for _ in range(q.num_col_)]
    s.row_value = [0.0] * q.num_row_; s.value_valid = True; s.dual_valid = False
    st = h.postsolve(s); pts.append(list(h.getSolution().col_value))
fix = {}; sub = []; other = 0
for j in range(n):
    if names[j] in keep: continue
    v = [pt[j] for pt in pts]
    if max(v) - min(v) < 1e-9: fix[j] = v[0]; continue
    hit = None
    for k in range(n):
        if k == j or names[k] not in keep: continue
        a = [pt[k] for pt in pts]
        if all(abs(x - y) < 1e-9 for x, y in zip(v, a)): hit = (k, 1); break
        if all(abs(x - (1 - y)) < 1e-9 for x, y in zip(v, a)): hit = (k, -1); break
    if hit: sub.append((j,) + hit)
    else: other += 1
print(p, 'off', off, 'removed', n - q.num_col_, 'fixed', len(fix), 'fixed int', sum(it[j] for j in fix), 'subst', len(sub), 'other', other)
def lpval(fixes, subs):
    g = load(); g.setOptionValue('presolve', 'off')
    g.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    for j, v in fixes.items():
        if it[j]: g.changeColBounds(j, v, v)
    for j, k, sgn in subs:
        if sgn == 1: g.addRow(0, 0, 2, [j, k], [1, -1])
        else: g.addRow(1, 1, 2, [j, k], [1, 1])
    g.run(); return g.getInfo().objective_function_value
print('LP raw', lpval({}, []), 'int fixings only', lpval(fix, []), 'subst only', lpval({}, sub), 'both', lpval(fix, sub))

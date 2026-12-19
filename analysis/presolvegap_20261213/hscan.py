# HiGHS の前処理の規則を 1 つ切る・1 つだけ入れるときの、前処理後の LP 緩和の値 (根の LP) を測る (cutgap の型 E、2026-12-13)
# 使い方 (リポジトリの根から): PYTHONPATH=<highspy 1.16.1> python3 analysis/presolvegap_20261213/hscan.py 問題 [式]
#   式: raw (前処理なし)、0 (既定)、off<k> (規則 k を切る)、on<k> (規則 5..23 を全部切って k だけ入れる)、all (5..23 を全部切る)。カンマ区切り
import highspy, sys, time
p = sys.argv[1]
ALL = sum(1 << k for k in range(5, 24))
specs = sys.argv[2].split(',') if len(sys.argv) > 2 else (['raw', '0', 'all'] + [f'off{k}' for k in range(5, 24)] + [f'on{k}' for k in range(5, 24)])
def lpval(q):
    q.integrality_ = [highspy.HighsVarType.kContinuous] * q.num_col_
    g = highspy.Highs(); g.setOptionValue('output_flag', False); g.setOptionValue('threads', 1); g.setOptionValue('presolve', 'off')
    g.passModel(q); g.run(); return g.getInfo().objective_function_value
for s in specs:
    t = time.time()
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1)
    h.readModel(f'.miplib_cache/{p}.mps')
    if s == 'raw':
        q = h.getLp()
    else:
        off = 0 if s == '0' else ALL if s == 'all' else (1 << int(s[3:])) if s.startswith('off') else ALL & ~(1 << int(s[2:]))
        h.setOptionValue('presolve_rule_off', off); h.presolve(); q = h.getPresolvedLp()
    tp = time.time() - t
    v = lpval(q)
    print(p, s, 'rows', q.num_row_, 'cols', q.num_col_, 'nnz', len(q.a_matrix_.value_), 'LP', round(v, 6), 'pre_s', round(tp, 1), flush=True)

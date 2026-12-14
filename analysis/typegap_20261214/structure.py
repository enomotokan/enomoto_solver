# 18 問の構造の数え (HEAD5 の依頼 2026-12-14、型ごとの調べ)。行を形で分ける (係数と列の種類の一致で決める。数の閾値は使わない)。
# 使い方 (リポジトリの根から): PYTHONPATH=<highspy> python3 analysis/typegap_20261214/structure.py 問題 [...]
import highspy, sys, collections, json
def kinds(p):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(f'.miplib_cache/{p}.mps'); lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    S = list(lp.a_matrix_.start_); I = list(lp.a_matrix_.index_); V = list(lp.a_matrix_.value_)
    lo = list(lp.col_lower_); up = list(lp.col_upper_); it = [int(t) != 0 for t in lp.integrality_]
    rl = list(lp.row_lower_); ru = list(lp.row_upper_); c = list(lp.col_cost_)
    ck = ['B' if it[j] and lo[j] == 0 and up[j] == 1 else ('I' if it[j] else 'C') for j in range(n)]
    rows = [[] for _ in range(m)]
    for j in range(n):
        for k in range(S[j], S[j + 1]): rows[I[k]].append((j, V[k]))
    cnt = collections.Counter(); ex = {}
    for i, r in enumerate(rows):
        L, U = rl[i], ru[i]
        kk = collections.Counter(ck[j] for j, _ in r)
        allb = kk['B'] == len(r)
        ones = all(abs(a) == 1 for _, a in r)
        pos1 = all(a == 1 for _, a in r)
        eq = L == U
        if len(r) == 0: t = 'empty'
        elif len(r) == 1: t = 'singleton'
        elif allb and pos1 and eq and L == 1: t = 'setpart (Σx=1)'
        elif allb and pos1 and not eq and U == 1 and L <= 0: t = 'setpack (Σx≤1)'
        elif allb and pos1 and L == 1 and U >= len(r): t = 'setcover (Σx≥1)'
        elif allb and pos1: t = 'cardinality (Σx 他の辺)'
        elif allb and len(r) == 2 and ones: t = 'binpair (x≤y・x+y≤1 など)'
        elif allb and len(r) == 3 and ones and sorted(a for _, a in r) in ([-1, -1, 1], [-1, 1, 1]): t = 'bin3 (積の線形化 z≥x+y−1 など)'
        elif allb and all(a > 0 for _, a in r) and not eq: t = 'knapsack (正の係数の 0-1)'
        elif allb: t = 'bin mixed sign'
        elif len(r) == 2 and kk['B'] == 1 and kk['C'] == 1: t = 'VUB/VLB (連続 1 + 0-1 1)'
        elif kk['B'] >= 1 and kk['C'] == 1 and len(r) > 2: t = 'bigM 連続 1 + 0-1 複数'
        elif kk['C'] == len(r) and ones and eq: t = 'flow 保存 (連続 ±1、等式)'
        elif kk['C'] == len(r) and ones: t = 'flow 容量など (連続 ±1、不等式)'
        elif kk['C'] == len(r): t = 'continuous 一般'
        elif kk['I'] == len(r): t = 'general int'
        else: t = 'mixed 一般'
        cnt[t] += 1
        if t not in ex: ex[t] = (L, [(ck[j], round(a, 3)) for j, a in r[:8]], U, len(r))
    cc = collections.Counter(ck)
    nobj = collections.Counter(ck[j] for j in range(n) if c[j] != 0)
    return {'rows': m, 'cols': n, 'col kinds': dict(cc), 'obj cols by kind': dict(nobj), 'row kinds': dict(cnt.most_common()), 'examples': ex}
for p in sys.argv[1:]:
    d = kinds(p)
    print('==', p, 'rows', d['rows'], 'cols', d['cols'], 'col kinds', d['col kinds'], 'obj', d['obj cols by kind'])
    for t, v in d['row kinds'].items(): print(f'   {v:7d}  {t:38s} ex {d["examples"][t]}')

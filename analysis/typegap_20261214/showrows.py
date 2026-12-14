# 行の形ごとに、列の名前つきで行をいくつか出す (構造を読むため)。使い方: python3 showrows.py 問題 [行の数]
import highspy, sys, collections
p = sys.argv[1]; k = int(sys.argv[2]) if len(sys.argv) > 2 else 2
h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(f'.miplib_cache/{p}.mps'); lp = h.getLp()
n, m = lp.num_col_, lp.num_row_; S = list(lp.a_matrix_.start_); I = list(lp.a_matrix_.index_); V = list(lp.a_matrix_.value_)
cn = list(lp.col_names_); rn = list(lp.row_names_); it = [int(t) != 0 for t in lp.integrality_]; lo = list(lp.col_lower_); up = list(lp.col_upper_); c = list(lp.col_cost_)
rl = list(lp.row_lower_); ru = list(lp.row_upper_)
rows = [[] for _ in range(m)]
for j in range(n):
    for q in range(S[j], S[j + 1]): rows[I[q]].append((j, V[q]))
seen = collections.Counter()
for i, r in enumerate(rows):
    key = (len(r) if len(r) < 12 else '12+', tuple(sorted(set(('B' if it[j] and lo[j] == 0 and up[j] == 1 else 'I' if it[j] else 'C') for j, _ in r))))
    seen[key] += 1
    if seen[key] <= k:
        print(f'{rn[i]} [{rl[i]}, {ru[i]}]: ' + ' '.join(f'{a:+g}*{cn[j]}' for j, a in r[:10]) + (' ...' if len(r) > 10 else ''))
print('obj sample:', [(cn[j], c[j]) for j in range(n) if c[j] != 0][:6], 'col sample:', cn[:5], cn[-5:])

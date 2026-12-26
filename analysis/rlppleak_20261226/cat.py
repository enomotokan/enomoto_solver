"""真値の分かっている小問題を 3〜4 個つないで、成分に分かれる問題を作る。cat.py 置き場 真値の出力 個数"""
import json, random, sys, highspy, numpy as np
out, tru, K = sys.argv[1], sys.argv[2], int(sys.argv[3]); S = '/tmp/claude-0/s/987882697773/scratchpad/mf'
T = {r['name']: r for r in map(json.loads, open(S + '/t.all'))}
pool = [n for n, r in T.items() if r['status'] == 'Optimal' and r.get('true') is not None and r.get('sense', 1) == 1 and 0.02 < r['time'] < 3]
print(len(pool), '問から')
g = random.Random(7)
for s in range(K):
    fam = g.choice(['any', 'same']); a = g.choice(pool)
    P = [n for n in pool if n.split('_')[0] == a.split('_')[0]] if fam == 'same' else pool
    cs = [g.choice(P) for _ in range(g.randint(3, 4))]
    h = highspy.Highs(); h.setOptionValue('output_flag', False); b = 0
    for c in cs:
        q = highspy.Highs(); q.setOptionValue('output_flag', False); q.readModel(f'{S}/mps/{c}.mps'); lp = q.getLp(); n = lp.num_col_; A = lp.a_matrix_
        for j in range(n):
            h.addVar(lp.col_lower_[j], lp.col_upper_[j]); h.changeColCost(b + j, lp.col_cost_[j])
            if len(lp.integrality_) and int(lp.integrality_[j]) == 1: h.changeColIntegrality(b + j, highspy.HighsVarType.kInteger)
        rows = [([], []) for _ in range(lp.num_row_)]
        st, ix, va = A.start_, A.index_, A.value_
        if A.format_ == highspy.MatrixFormat.kColwise:
            for j in range(n):
                for k in range(st[j], st[j + 1]): rows[ix[k]][0].append(b + j); rows[ix[k]][1].append(va[k])
        else:
            for i in range(lp.num_row_):
                for k in range(st[i], st[i + 1]): rows[i][0].append(b + ix[k]); rows[i][1].append(va[k])
        for i, (I, V) in enumerate(rows): h.addRow(lp.row_lower_[i], lp.row_upper_[i], len(I), I, V)
        h.changeObjectiveOffset(h.getLp().offset_ + lp.offset_); b += n
    h.writeModel(f'{out}/cx_{s}.mps'); z = sum(T[c]['true'] for c in cs)
    open(tru, 'a').write(json.dumps(dict(name=f'cx_{s}', status='Optimal', time=0.0, objective=z, bound=z, nodes=0, sense=1, viol=0.0, true=z, comps=cs)) + '\n')

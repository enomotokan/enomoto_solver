"""畳んだ問題を「最初の下界」として入れる形の見積もり: python summ_early.py 結果.jsonl...
畳んだ問題 (of・pf) が既定の根の秒 T の 1% 以下 (か 0.02 秒以下) で最適まで解けたものを、既定の根のカット後の下界と比べる。
既定がその下界に届いた秒は記録がないので、T (根の全部の秒) を上限として出す。値は最小化の形"""
import collections, json, sys
D = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f): r = json.loads(l); D[r['n']][r['arm']] = r
C = collections.defaultdict(list); N = 0
for n, a in D.items():
    if 'end' not in a: continue
    N += 1; d = a['def']; T = d.get('time') or 300; s = -1 if 'max' in d.get('sense', '') else 1
    X = [(a[k]['best_bound'], a[k]['time'], k) for k in ('of', 'pf') if k in a and a[k]['status'] == 'optimal' and a[k]['time'] <= max(.01 * T, .02)]
    inf = [k for k in ('of', 'pf') if k in a and a[k]['status'] == 'infeasible' and a[k]['time'] <= max(.01 * T, .02)]
    if inf: C['畳んだ問題が実行不能を証明'].append((n, inf, d['status'], round(T, 1))); continue
    if not X: C['1% では解けない・畳んだ形がない'].append((n,)); continue
    v, t, k = max(X, key=lambda x: (x[0], -x[1]))
    if d['status'] == 'infeasible': C['下回る'].append((n, v, '既定は実行不能を証明', round(T, 1))); continue
    b = s * d['best_bound'] if d.get('best_bound') is not None else -1e300
    e = 1e-6 * (1 + abs(b)) if abs(b) < 1e200 else 0
    g = '(a) 超える' if v > b + e else '(b) 等しい' if v >= b - e else '下回る'
    if g != '下回る' and d['status'] == 'time_limit': g += ' (既定の根は 300 秒で終わらず)'
    C[g].append((n, '畳', v, f'{t:.3f}s', k, '既定', b, d['status'], round(T, 1)))
print('済み', N, {k: len(v) for k, v in C.items()})
for k, v in C.items():
    if k.startswith('1%'): print(k, [i[0] for i in v]); continue
    print(k, '既定の根の秒の合計 %.1f' % sum(i[-1] for i in v)); [print('   ', *i) for i in sorted(v, key=lambda i: -i[-1])]

# fd15 の切 (…_0) と入 (…_1) を問題ごとに並べ、秒+10・RSS・ノードの比と目的値の食い違いを出す
# 使い方: python3 f15sum.py [-v] res15_0.jsonl res15_1.jsonl ...
import json, math, sys, random
a = sys.argv[1:]; v = '-v' in a; a = [x for x in a if x != '-v']
d = {}
for i, f in enumerate(a):
    for l in open(f):
        r = json.loads(l); d.setdefault((r['problem'].split('__')[0], i, r['problem'], r['seed']), {})[r['tag'][-1]] = r
sec = lambda r: min(r['result'].get('time') or r['wall'], r['tl'])
g = lambda x: math.exp(sum(map(math.log, x)) / len(x))
per = {}; bad = []; opt = {'0': 0, '1': 0}; n = 0
for k, p in sorted(d.items()):
    if len(p) < 2: print('片方だけ', k); continue
    n += 1; x, y = p['0'], p['1']; X, Y = x['result'], y['result']
    for t in '01': opt[t] += p[t]['result'].get('status') == 'optimal'
    q = ((sec(y) + 10) / (sec(x) + 10), y['rss_kb'] / x['rss_kb'], (max(Y.get('nodes') or 0, 0) + 10) / (max(X.get('nodes') or 0, 0) + 10))
    per.setdefault(k[0], []).append(q)
    if X.get('status') == Y.get('status') == 'optimal' and abs(X['objective'] - Y['objective']) > 1e-4 * max(1, abs(X['objective'])): bad.append((k, X['objective'], Y['objective']))
    for t in '01':
        if p[t]['result'].get('status') not in ('optimal', 'time_limit'): bad.append((k, t, p[t]['result'].get('status')))
    if v: print(f"{k[2]:28s} 秒 {sec(x):6.1f} {sec(y):6.1f}  ノード {X.get('nodes')} {Y.get('nodes')}  RSS {x['rss_kb']//1024} {y['rss_kb']//1024}  {X.get('status')} {Y.get('status')}")
m = {k: [g([q[j] for q in w]) for j in range(3)] for k, w in per.items()}
def ci(j):
    ks = list(m); random.seed(1); s = sorted(g([m[random.choice(ks)][j] for _ in ks]) for _ in range(4000)); return s[100], s[3899]
print(f"{len(m)} 問 {n} 組  最適 切 {opt['0']} 入 {opt['1']}  食い違い・異常 {bad}")
for j, s in enumerate(['秒+10', 'RSS', 'ノード+10']): print(f"  {s} の比 {g([w[j] for w in m.values()]):.3f} [{ci(j)[0]:.3f}, {ci(j)[1]:.3f}]")
o = sorted(m, key=lambda k: m[k][0])
print('  速い', [(k, round(m[k][0], 2)) for k in o[:8]]); print('  遅い', [(k, round(m[k][0], 2)) for k in o[::-1][:8]])
o = sorted(m, key=lambda k: m[k][1]); print('  RSS 減', [(k, round(m[k][1], 2)) for k in o[:8]], '増', [(k, round(m[k][1], 2)) for k in o[::-1][:5]])

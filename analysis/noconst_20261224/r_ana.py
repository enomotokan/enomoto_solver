# python3 r_ana.py res_r_p58.jsonl: P58 1T の ×1・q1 の、n0 に対する nR の (手間 + 10) の比。区間は元の問題で引き直す
import collections, gzip, json, math, random, re, sys
T = {}
for l in open(sys.argv[1]):
    r = json.loads(l); x = r['result']
    m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", 'rt').read(), re.M)
    T[r['problem'], r['tag']] = (int(m[-1]) * 1e-9 if m else 0.0, x['status'], x.get('objective'), x.get('nodes'), x.get('time'), x.get('bound'))
P = [p for p, t in T if t == 'nR' and (p, 'n0') in T]
def show(name, ps):
    g = collections.defaultdict(list)
    for p in ps: g[p.split('__')[0]].append(math.log((T[p, 'nR'][0] + 10) / (T[p, 'n0'][0] + 10)))
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda x: math.exp(sum(a for a, _ in x) / sum(b for _, b in x))
    rng = random.Random(1); b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    s = [sum(T[p, t][1] == 'optimal' for p in ps) for t in ('n0', 'nR')]
    print(f'{name}: {len(ps)} 組 比 {e(w):.3f} [{b[100]:.3f}, {b[3899]:.3f}] 解けた {s[0]} → {s[1]}')
for v in ('', 'q1', 'q2', 'q3'):
    ps = [p for p in P if (p.split('__') + [''])[1] == v]
    if ps: show(v or '×1', ps)
show('全部', P); show('全部 (noswot を除く)', [p for p in P if not p.startswith('noswot')])
for p in P:
    a, b = T[p, 'n0'], T[p, 'nR']
    if a[1] == b[1] == 'optimal' and abs(a[2] - b[2]) > 1e-6 * max(1, abs(a[2])): print('値の違い', p, a[2], b[2])
q = sorted(((T[p, 'nR'][0] + 10) / (T[p, 'n0'][0] + 10), p) for p in P)
for r, p in q[::-1]:
    if abs(r - 1) > 0.05 or T[p, 'n0'][1] != T[p, 'nR'][1]: print(f'  {r:.2f} {p}', T[p, 'n0'][1], T[p, 'nR'][1], 'ノード', T[p, 'n0'][3], T[p, 'nR'][3], '秒 %.0f %.0f' % (T[p, 'n0'][4] or 0, T[p, 'nR'][4] or 0))

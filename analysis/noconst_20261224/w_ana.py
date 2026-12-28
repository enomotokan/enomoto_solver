# 根に確定する直し (next.md §6.25) の集計。引数: w0.jsonl w1.jsonl 既定の接尾 (1T は s1)。1T は手間 (TICKS)、4T は秒。どちらも (値 + 10) の比
import collections, gzip, json, math, random, re, sys
X = {'rentacar', 'ran12x21', 'nh97_tension', 'beasleyC3', 'acc-tight5', 'neos-555884'}
sol = {}
for l in open('../../scripts/miplib2017-v31.solu'):
    a = l.split()
    if a and a[0] == '=opt=' and len(a) > 2: sol[a[1]] = float(a[2])
D = collections.defaultdict(dict); T4 = False
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); x = r['result']; T4 |= r['threads'] == 4
        m = []
        if r['threads'] == 1:
            s = gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", 'rt', errors='replace').read()
            m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', s, re.M)
        x['k'] = int(m[-1]) * 1e-9 if m else None; D[r['problem']][r['tag']] = x
for v in D.values():
    for a, b in (('x0', 'w0'), ('x1', 'w1')):
        if a in v: v[b] = v.pop(a)
D = {p: v for p, v in D.items() if len(v) == 2}
ok = lambda x: x['status'] == 'optimal'
bad = [(p, t, x['status'], x.get('objective'), sol.get(p.split('__')[0])) for p, v in D.items() for t, x in v.items() if x['status'] not in ('optimal', 'time_limit') or ok(x) and p.split('__')[0] in sol and abs(x['objective'] - sol[p.split('__')[0]]) > 1e-4 * max(1, abs(sol[p.split('__')[0]]))]
bad += [(p, v['w0']['objective'], v['w1']['objective']) for p, v in D.items() if ok(v['w0']) and ok(v['w1']) and abs(v['w0']['objective'] - v['w1']['objective']) > 1e-6 * max(1, abs(v['w0']['objective']))]
print('答えの違い', bad)
def show(ks, n):
    if not ks: return {}
    g = collections.defaultdict(list); ch = 0
    for p in ks:
        a, b = D[p]['w0'], D[p]['w1']
        if T4:
            if not (ok(a) or ok(b)): continue
            y = [min(x['time'], 300) if ok(x) else 300 for x in (a, b)]
        elif ok(a) and ok(b): y = [a['k'], b['k']] if a['k'] and b['k'] else [a['time'], b['time']]
        else: continue
        ch += (a.get('nodes'), a['k']) != (b.get('nodes'), b['k']); g[p.split('__')[0]].append(math.log((y[1] + 10) / (y[0] + 10)))
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda q: math.exp(sum(s for s, _ in q) / sum(c for _, c in q)); rng = random.Random(1)
    b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    print(f"{n}: {sum(c for _, c in w)} 組 {e(w):.4f} [{b[100]:.4f}, {b[3899]:.4f}] 道筋の変わった組 {ch} 解けた {sum(ok(D[p]['w0']) for p in ks)}→{sum(ok(D[p]['w1']) for p in ks)}")
    return g
P = [p for p in D if p.split('__')[0] not in X | {'noswot'}]; g = show(P, 'P58 (noswot を除く)')
for q in ('', 'q1', 'q2'): show([p for p in P if (p.split('__') + [''])[1] == q], ' 並び ' + (q or '×1'))
g |= show([p for p in D if p.split('__')[0] in X], 'P58 の外の 6 問')
for p, v in sorted(g.items(), key=lambda a: -sum(a[1])):
    if max(map(abs, v)) > .02: print(f'  {p} {math.exp(sum(v) / len(v)):.2f} ({" ".join(f"{math.exp(x):.2f}" for x in v)})')
print('片方だけ解けた', [(p, v['w0']['status'], v['w1']['status']) for p, v in D.items() if ok(v['w0']) != ok(v['w1'])])

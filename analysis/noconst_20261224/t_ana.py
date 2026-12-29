# next.md §6.25.3: 先端 (t0) と、根に確定する直しを merge した版 (t1) の 1T の手間 (TICKS) + 10 の比 (res_t_1t.jsonl)
import collections, gzip, json, math, random, re
D = collections.defaultdict(dict)
sol = {a[1]: float(a[2]) for a in map(str.split, open('../../scripts/miplib2017-v31.solu')) if len(a) > 2 and a[0] == '=opt='}
for l in open('res_t_1t.jsonl'):
    r = json.loads(l); x = r['result']; s = gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s1.log.gz", 'rt', errors='replace').read()
    m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', s, re.M); x['k'] = int(m[-1]) * 1e-9 if m else x.get('time'); D[r['problem']][r['tag']] = x
ok = lambda x: x['status'] == 'optimal'; o = lambda p: p.split('__')[0]
print('誤答', [(p, t, x['status'], x.get('objective')) for p, v in D.items() for t, x in v.items() if x['status'] not in ('optimal', 'time_limit') or ok(x) and o(p) in sol and abs(x['objective'] - sol[o(p)]) > 1e-4 * max(1, abs(sol[o(p)]))])
def show(P, n):
    g = collections.defaultdict(list); c = 0
    for p in P:
        a, b = D[p]['t0'], D[p]['t1']
        if ok(a) and ok(b): g[o(p)].append(math.log((b['k'] + 10) / (a['k'] + 10))); c += (a.get('nodes'), a['k']) != (b.get('nodes'), b['k'])
    if not g: return
    w = list(g.values()); e = lambda q: math.exp(sum(map(sum, q)) / sum(map(len, q))); rng = random.Random(1); b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    print(f"{n}: {sum(map(len, w))} 並び {e(w):.4f} [{b[100]:.4f}, {b[3899]:.4f}] 変わった {c} 解けた {sum(ok(D[p]['t0']) for p in P)}→{sum(ok(D[p]['t1']) for p in P)}")
    return g
P = [p for p in D if len(D[p]) == 2 and o(p) != 'noswot']
g = show(P, '全体'); show([p for p in P if o(p) not in ('rentacar', 'ran12x21')], 'P58')
for p, v in sorted(g.items(), key=lambda a: sum(a[1]) / len(a[1])):
    if any(v): print(f'  {p} {math.exp(sum(v) / len(v)):.4f} ({" ".join(f"{math.exp(x):.3f}" for x in v)})')
print('rentacar の手間', [(p, round(D[p]['t0']['k'], 2), round(D[p]['t1']['k'], 2), D[p]['t0']['nodes'], D[p]['t1']['nodes']) for p in D if o(p) == 'rentacar'])

# next.md §6.26: 落とす従属な行の選び方 (res_deprow_1t.jsonl、p0 = 既定、ps = 短い行を落とす、pl = 長い行を落とす) の集計。1T の手間 (TICKS) + 10 の比
import collections, gzip, json, math, random, re
D = collections.defaultdict(dict)
sol = {a[1]: float(a[2]) for a in map(str.split, open('../../scripts/miplib2017-v31.solu')) if len(a) > 2 and a[0] == '=opt='}
for l in open('res_deprow_1t.jsonl'):
    r = json.loads(l); x = r['result']
    m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s1.log.gz", 'rt', errors='replace').read(), re.M)
    x['k'] = int(m[-1]) * 1e-9 if m else x.get('time'); D[r['problem']][r['tag']] = x
ok = lambda x: x['status'] == 'optimal'; o = lambda p: p.split('__')[0]
print('誤答', [(p, t, x['status'], x.get('objective')) for p, v in D.items() for t, x in v.items() if x['status'] not in ('optimal', 'time_limit') or ok(x) and o(p) in sol and abs(x['objective'] - sol[o(p)]) > 1e-4 * max(1, abs(sol[o(p)]))])
for t in ('ps', 'pl'):
    g = collections.defaultdict(list); lost = []
    for p, v in D.items():
        if len(v) < 3: continue
        a, b = v['p0'], v[t]
        if ok(a) != ok(b): lost.append((p, a['status'], b['status']))
        if ok(a) and ok(b) and (a.get('nodes'), a['k']) != (b.get('nodes'), b['k']): g[o(p)].append(math.log((b['k'] + 10) / (a['k'] + 10)))
    def e(q): return math.exp(sum(sum(v) for v in q) / sum(map(len, q)))
    for n, w in (('変わった並び全部', list(g.values())), ('ran12x21 を除く', [v for p, v in g.items() if p != 'ran12x21'])):
        rng = random.Random(1); b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000)); print(f'{t} {n}: {sum(map(len, w))} 並び {len(w)} 問 {e(w):.4f} [{b[100]:.4f}, {b[3899]:.4f}]')
    for p, v in sorted(g.items(), key=lambda a: -sum(a[1]) / len(a[1])): print(f'   {p} {math.exp(sum(v) / len(v)):.3f} ({" ".join(f"{math.exp(x):.2f}" for x in v)})')
    print('   片方だけ解けた', lost)

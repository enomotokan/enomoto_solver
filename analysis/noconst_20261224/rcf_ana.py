# next.md §6.25.1 の 3: 直しが働いた並びだけの入切 (res_rcf_4t.jsonl、f0 = 直しなし、f1 = 直しあり) の集計。(秒 + 10) の比、区間は元の問題の引き直し
import collections, gzip, json, math, random, re
D = collections.defaultdict(dict); first = {}
for l in open('res_rcf_4t.jsonl'):
    r = json.loads(l); k = r['problem'], r['seed']; first.setdefault(k, r['tag']); D[k][r['tag']] = r['result']
sol = {a[1]: float(a[2]) for a in map(str.split, open('../../scripts/miplib2017-v31.solu')) if len(a) > 2 and a[0] == '=opt='}
ok = lambda x: x['status'] == 'optimal'; y = lambda x: min(x['time'], 300) if ok(x) else 300
print('誤答', [(k, t, x['status'], x.get('objective')) for k, v in D.items() for t, x in v.items() if x['status'] not in ('optimal', 'time_limit') or ok(x) and (o := sol.get(k[0].split('__')[0])) is not None and abs(x['objective'] - o) > 1e-4 * max(1, abs(o))])
def show(ks, n):
    g = collections.defaultdict(list)
    for k in ks:
        a, b = D[k]['f0'], D[k]['f1']
        if ok(a) or ok(b): g[k[0].split('__')[0]].append(math.log((y(b) + 10) / (y(a) + 10)))
    if not g: return
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda q: math.exp(sum(s for s, _ in q) / sum(c for _, c in q)); rng = random.Random(1)
    b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    print(f"{n}: {sum(c for _, c in w)} 組 {e(w):.4f} [{b[100]:.4f}, {b[3899]:.4f}] 解けた {sum(ok(D[k]['f0']) for k in ks)}→{sum(ok(D[k]['f1']) for k in ks)}")
    return g
K = [k for k in D if len(D[k]) == 2]; show(K, '全体')
for s in (2, 3, 4, 5): show([k for k in K if k[1] == s], f' 種 {s}')
for t in ('f0', 'f1'): show([k for k in K if first[k] == t], f' {t} が先')
for p in sorted({k[0].split('__')[0] for k in K}): show([k for k in K if k[0].split('__')[0] == p], ' ' + p)
n = sum('ROOTCOMMIT on true' in gzip.open(f"../removeC_20261224/logs/f1_{p}_s{s}.log.gz", 'rt', errors='replace').read() for p, s in K)
print(f'f1 で確定が起きた走 {n}/{len(K)}')

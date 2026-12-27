# python3 one_ana.py 結果 [tick]: 既定 (札の終わりが def か n0) に対する腕ごとの (値 + 10) の比。tick なら手間 (ログから)、なければ秒
import collections, gzip, json, math, re, sys
tick = sys.argv[2:] == ['tick']
T = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l); x = r['result']; v = x.get('time') or r['tl']
    if tick:
        t = gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", 'rt').read()
        v = int(re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', t, re.M)[-1]) * 1e-9
    T[r['problem']][r['tag'], r['seed']] = (v, x['status'] == 'optimal', x.get('nodes'), x.get('objective'))
for p, d in T.items():
    tags = list(dict.fromkeys(t for t, _ in d)); base = next(t for t in tags if t.endswith('def') or t == 'n0')
    seeds = sorted({s for _, s in d}); print(p, '種', seeds)
    for t in tags:
        q = [(s, d[t, s]) for s in seeds if (t, s) in d and (base, s) in d]
        lr = [math.log((v[0] + 10) / (d[base, s][0] + 10)) for s, v in q]
        print(f'  {t:11s} 比 {math.exp(sum(lr) / len(lr)):.3f} 重い {sum(x > 1e-4 for x in lr)}/{len(lr)}', ' '.join(f'{v[0]:.0f}{"" if v[1] else "*"}' for _, v in q), '| 比', ' '.join(f'{math.exp(x):.2f}' for x in lr), '| ノード', ' '.join(str(v[2]) for _, v in q))
    o = {round(v[3], 5) for v in d.values() if v[1]}; print('  解けた走の値', o)

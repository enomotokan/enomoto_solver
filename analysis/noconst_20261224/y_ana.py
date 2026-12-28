# §6.17 の足しを読む: P58 の外で 1T の道筋が変わった問題・解けた/解けなくなった問題、4T の足し (csched008・mushroom-best) の種ごとの比
import collections, gzip, json, math, re
R = collections.defaultdict(dict)
for l in open('res_y_out.jsonl'):
    r = json.loads(l); x = r['result']
    m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", 'rt').read(), re.M)
    R[r['problem']][r['tag']] = (x['status'], x.get('nodes'), int(m[-1]) if m else 0, x.get('time') or 0, x.get('objective'))
both = [p for p in R if len(R[p]) == 2 and all(v[0] == 'optimal' for v in R[p].values())]
ch = [p for p in both if R[p]['n0'][1:3] != R[p]['nR'][1:3]]; nd = [p for p in both if R[p]['n0'][1] != R[p]['nR'][1]]
o = lambda L: len({p.split('__')[0] for p in L})
print('組', len(R), '両方解けた', len(both), o(both), '手間かノードが違う', len(ch), o(ch), 'ノードが違う', len(nd), o(nd))
print('状態', collections.Counter((v['n0'][0], v['nR'][0]) for v in R.values()))
for p, v in R.items():
    if v['n0'][0] != v['nR'][0]: print('状態の違い', p, v)
for S, n in ((ch, '手間が違う'), ([p for p in ch if '__' not in p], '×1'), ([p for p in ch if '__' in p], 'q1')):
    w = [math.log((R[p]['nR'][2]*1e-9+10)/(R[p]['n0'][2]*1e-9+10)) for p in S]; print(n, len(S), round(math.exp(sum(w)/max(1,len(w))), 3), '1.02 倍超', sum(x > math.log(1.02) for x in w), '1/1.02 倍未満', sum(x < -math.log(1.02) for x in w))
for f in ('res_y_mb.jsonl', 'res_y_cs.jsonl'):
    D = collections.defaultdict(dict)
    for l in open(f):
        r = json.loads(l); D[r['problem'], r['seed']][r['tag']] = r['result']
    w = []
    for k, v in sorted(D.items()):
        q = (v['g_R']['time']+10)/(v['g_def']['time']+10); w.append(math.log(q))
        print(*k, *(f"{t} {v[t]['time']:.0f}秒 {v[t]['status']} {v[t]['objective']} {v[t]['nodes']}" for t in ('g_def', 'g_R')), f'{q:.2f}')
    print('平均', round(math.exp(sum(w)/len(w)), 3))

"""HEURBAL だけの P58 1T の集計 (種 1〜8)。

種 1・2 = f6547fc2e6 の hb 単独、種 3 = 517202c7d4 の hb+c12 (hb 単独の代わり)、
種 4〜8 = 517202c7d4 の hb 単独。種 4・5 は道筋が変わった 22 問だけなので、
「全 58 問」では残り 36 問の比を 1 と置く。比は (t+10) の幾何平均の比、時間切れは 300 秒。
"""
import json, math, random
from collections import defaultdict
D = defaultdict(dict)
def load(f, d, h):
    for r in map(json.loads, open(f)):
        if r['tag'] in (d, h):
            D[r['problem'], r['seed']]['def' if r['tag'] == d else 'hb'] = r['result']
for f in ('s1_GU3W', 's1_FMjE', 's2_FMjE'):
    load(f'res_p58_3arm_t1_{f}.jsonl', 'p58_def', 'p58_hb')
load('res_hbc12_Eug.jsonl', 'p58hc1_def', 'p58hc1_hbc12')
load('res_hb1t_s48_Eug.jsonl', 'hb1t_def', 'hb1t_hb')
assert all(len(v) == 2 for v in D.values())
P = sorted({p for p, _ in D}); C22 = sorted({p for p, s in D if s == 4})
ok = lambda r: r['status'] == 'optimal'
T = lambda r: min(r['time'], 300.) if ok(r) else 300.
lr = lambda k: math.log((T(D[k]['hb']) + 10) / (T(D[k]['def']) + 10))
def boot(groups, n=20000):
    """groups = 組ごとの log 比の並び。組を単位に引き直す。"""
    rnd = random.Random(1)
    m = lambda gs: math.exp(sum(map(sum, gs)) / sum(map(len, gs)))
    b = sorted(m(rnd.choices(groups, k=len(groups))) for _ in range(n))
    return f'{m(groups):.3f} [{b[int(.025*n)]:.3f}, {b[int(.975*n)]:.3f}]'
def show(name, ks, fill=0):
    g = defaultdict(list)
    for k in ks: g[k[0]].append(lr(k))
    if fill:
        for p in P:
            g[p] += [0.] * (fill - len(g[p]))
    pairs = [[x] for v in g.values() for x in v]
    a = sum(ok(D[k]['def']) for k in ks); b = sum(ok(D[k]['hb']) for k in ks)
    print(f'{name}: 組単位 {boot(pairs)}  問題単位 {boot(list(g.values()))}  測った組 {len(ks)} 解けた数 既定 {a} / hb {b}')
S = lambda ss, ps=P: [(p, s) for p in ps for s in ss if (p, s) in D]
show('全58問 種1-5 (種4・5の36問は比1)', S(range(1, 6)), 5)
show('全58問 種1・2・4・5 (種3を除く)', S((1, 2, 4, 5)), 4)
show('22問 種1-5', S(range(1, 6), C22))
show('22問 種1・2・4・5', S((1, 2, 4, 5), C22))
show('22問 種4・5 (選んだ後の種だけ)', S((4, 5), C22))
for s in range(1, 6): show(f'  種{s}', S((s,)))
for p in ('mc11', 'swath1', 'qiu', 'neos-1456979'):
    show(f'{p} 種1-8', S(range(1, 9), [p]))
    show(f'{p} 種4-8', S(range(4, 9), [p]))
    print('   ', [(s, round(T(D[p, s]['def']), 1), round(T(D[p, s]['hb']), 1)) for s in range(1, 9)])
ks = list(D)
print('道が変わった組', sum(D[k]['def']['nodes'] != D[k]['hb']['nodes'] for k in ks), '/', len(ks))
print('解けた/解けないが違う', [(k, D[k]['def']['status'], D[k]['hb']['status']) for k in ks if ok(D[k]['def']) != ok(D[k]['hb'])])
print('目的値の食い違い', [k for k in ks if ok(D[k]['def']) and ok(D[k]['hb']) and abs(D[k]['def']['objective'] - D[k]['hb']['objective']) > 1e-5 * max(1, abs(D[k]['def']['objective']))])

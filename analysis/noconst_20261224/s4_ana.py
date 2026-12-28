# 7 値の束 S の 4T (next.md §6.20): R の 4T (res_r_4t) のうち S と R で道筋が違う 3 問だけを res_s_4t に置き換えた P58 の比と、csched008 の種 7〜10
import collections, json, math, random
def load(f, a, b):
    D = collections.defaultdict(dict)
    for l in open(f):
        r = json.loads(l)
        if r['tag'] in (a, b): D[r['problem'], r['seed']][{a: 0, b: 1}[r['tag']]] = r['result']
    return D
D = load('res_r_4t.jsonl', 'f_def', 'f_R'); N = load('res_s_4t.jsonl', 'h_def', 'h_S')
D.update(N); t = lambda x, tl: x['time'] if x['status'] == 'optimal' else tl
def ratio(v, tl): return math.log((t(v[1], tl) + 10) / (t(v[0], tl) + 10))
def stat(ks, n):
    g = collections.defaultdict(list)
    for k in ks: g[k[0]].append(ratio(D[k], 300))
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda x: math.exp(sum(a for a, _ in x) / sum(b for _, b in x)); rng = random.Random(1)
    b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000)); print(f'{n}: {len(ks)} 組 {e(w):.3f} [{b[100]:.3f}, {b[3899]:.3f}] 1.02 倍超 {sum(ratio(D[k], 300) > math.log(1.02) for k in ks)}')
    return g
g = stat(list(D), 'P58 4T'); [stat([k for k in D if k[1] == s], f'種 {s}') for s in (1, 2)]
stat([k for k in D if k[0] not in ('noswot', 'physiciansched6-2')], 'noswot・physiciansched6-2 を除く')
print('解けた', *(sum(v[i]['status'] == 'optimal' for v in D.values()) for i in (0, 1)), '値の違い', [k for k, v in D.items() if v[0]['status'] == v[1]['status'] == 'optimal' and abs(v[0]['objective'] - v[1]['objective']) > 1e-6 * max(1, abs(v[0]['objective']))])
print(' '.join(f'{p}:{math.exp(sum(v)/len(v)):.2f}({",".join(f"{math.exp(x):.2f}" for x in v)})' for p, v in sorted(g.items(), key=lambda a: -sum(a[1]) / len(a[1])) if abs(sum(v) / len(v)) > .05))
for D2, tl in ((N, 300), (load('res_s_cs.jsonl', 'h_def', 'h_S'), 900)):
    for k, v in sorted(D2.items()): print(*k, *(f"{x['time']:.0f}秒 {x['status']} {x['objective']} 下界 {x['bound']} {x['nodes']}" for x in (v[0], v[1])), f'{math.exp(ratio(v, tl)):.2f}')
    print('平均', round(math.exp(sum(ratio(v, tl) for v in D2.values()) / len(D2)), 3))

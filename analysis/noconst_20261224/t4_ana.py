# 5 値の束 T の P58 4T (next.md §6.22): 既定と同じ問題は比 1、S と同じ問題は res_s_4t (なければ res_r_4t)、残りは res_u_4t
import collections, json, math, random
C = json.load(open('t4_class.json')); D = {}
for f, a, b in (('res_r_4t.jsonl', 'f_def', 'f_R'), ('res_s_4t.jsonl', 'h_def', 'h_S'), ('res_u_4t.jsonl', 'u_def', 'u_T')):
    E = collections.defaultdict(dict)
    for l in open(f):
        r = json.loads(l)
        if r['tag'] in (a, b): E[r['problem'], r['seed']][r['tag'] == b] = r['result']
    D.update(E)
for k in D:
    if k[0] not in C['S'] + C['new']: D[k][True] = D[k][False]
t = lambda x: x['time'] if x['status'] == 'optimal' else 300
q = {k: math.log((t(v[True]) + 10) / (t(v[False]) + 10)) for k, v in D.items()}
def stat(ks, n):
    g = collections.defaultdict(list)
    for k in ks: g[k[0]].append(q[k])
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda x: math.exp(sum(a for a, _ in x) / sum(b for _, b in x)); rng = random.Random(1)
    b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000)); print(f'{n}: {len(ks)} 組 {e(w):.3f} [{b[100]:.3f}, {b[3899]:.3f}] 1.02 倍超 {sum(q[k] > math.log(1.02) for k in ks)}')
    return g
g = stat(list(D), 'P58 4T'); [stat([k for k in D if k[1] == s], f'種 {s}') for s in (1, 2)]
stat([k for k in D if k[0] not in ('noswot', 'physiciansched6-2')], 'noswot・physiciansched6-2 を除く'); stat([k for k in D if k[0] in C['new']], '新しく回した 6 問')
ok = lambda x: x['status'] == 'optimal'
print('解けた', *(sum(ok(v[i]) for v in D.values()) for i in (False, True)), '値の違い', [k for k, v in D.items() if ok(v[0]) and ok(v[1]) and abs(v[0]['objective'] - v[1]['objective']) > 1e-6 * max(1, abs(v[0]['objective']))])
print(' '.join(f'{p}:{math.exp(sum(v)/len(v)):.2f}({",".join(f"{math.exp(x):.2f}" for x in v)})' for p, v in sorted(g.items(), key=lambda a: -sum(a[1])) if abs(sum(v) / len(v)) > .03))

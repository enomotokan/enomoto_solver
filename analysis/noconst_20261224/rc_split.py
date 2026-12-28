# next.md §6.25.1: 記録の ROOTCOMMIT の行から、直しが働いた並び (F) を出し、res_w_4t の比を F とそれ以外に分ける。引数: 次の仕事の書き出し先 (なくてもよい)
import collections, gzip, json, math, random, re, sys
J = [json.loads(l) for l in open('res_rc1.jsonl')]
F = {}; W = collections.Counter()
for r in J:
    s = gzip.open(f"../removeC_20261224/logs/rc1_{r['problem']}_s{r['seed']}.log.gz", 'rt', errors='replace').read()
    m = re.findall(r'ROOTCOMMIT on (\w+) at (\S+) stack (\d+) submip (\w+)', s)
    c = collections.Counter((a[1], a[3]) for a in m if a[0] in ('true', '1') and int(a[2]) > 0)
    if c: F[r['problem']] = c; W.update(c.keys())
print('記録', len(J), '走。直しが働いた並び', len(F), '元の問題', len({p.split('__')[0] for p in F})); print('場所ごとの並びの数', dict(W))
for p, c in F.items(): print(' ', p, dict(c))
D = collections.defaultdict(dict)
for l in open('res_w_4t.jsonl'):
    r = json.loads(l); D[r['problem']][r['tag'].replace('x', 'w')] = r['result']
ok = lambda x: x['status'] == 'optimal'; y = lambda x: min(x['time'], 300) if ok(x) else 300
def show(ks, n):
    g = collections.defaultdict(list)
    for p in ks:
        a, b = D[p]['w0'], D[p]['w1']
        if ok(a) or ok(b): g[p.split('__')[0]].append(math.log((y(b) + 10) / (y(a) + 10)))
    if not g: return
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda q: math.exp(sum(s for s, _ in q) / sum(c for _, c in q)); rng = random.Random(1)
    b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    print(f"{n}: {sum(c for _, c in w)} 組 {e(w):.4f} [{b[100]:.4f}, {b[3899]:.4f}] 解けた {sum(ok(D[p]['w0']) for p in ks)}→{sum(ok(D[p]['w1']) for p in ks)}")
P = [p for p in D if len(D[p]) == 2 and p.split('__')[0] != 'noswot' and p in {r['problem'] for r in J}]
show(P, '全体'); show([p for p in P if p in F], 'F'); show([p for p in P if p not in F], 'F 以外')
if len(sys.argv) > 1:
    K = [(p, s) for s in (2, 3, 4, 5) for p in sorted(F) if p.split('__')[0] != 'noswot']
    # 先に走る腕を 1 組ごとに入れ替える (res_w_4t は直しなしが常に先だった)
    json.dump([[p, s, 300, 'f' + v, {'THREADS': '4', 'ENOMOTO_T_ROOTCOMMIT': v} | ({'ENOMOTO_MIP_REORDER': '0'} if '__q' in p else {})] for i, (p, s) in enumerate(K) for v in ('01' if i % 2 else '10')], open(sys.argv[1], 'w'))

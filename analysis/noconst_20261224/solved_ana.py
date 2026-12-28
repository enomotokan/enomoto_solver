# python3 solved_ana.py 札...: 既定 n0 と札の両方が解けた組だけの (手間 + 10) の比。時間切れの走の手間は台の混み具合で揺れる (道筋の同じ腕でも 0.7〜1.2) ので除く。結果は RES=<glob> で変えられる
import collections, glob, gzip, json, math, os, random, re, sys
T = {}
for f in glob.glob(os.environ.get('RES', 'res_r_*.jsonl')):
    for l in open(f):
        r = json.loads(l); x = r['result']
        if r['threads'] != 1 or r['seed'] != 1 or r['tag'] not in ['n0'] + sys.argv[1:]: continue
        m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", 'rt').read(), re.M)
        T[r['problem'], r['tag']] = (int(m[-1]) * 1e-9 if m else 0.0, x['status'], x.get('objective'), x.get('nodes'))
def show(name, t, ps):
    if not ps: return
    g = collections.defaultdict(list)
    for p in ps: g[p.split('__')[0]].append(math.log((T[p, t][0] + 10) / (T[p, 'n0'][0] + 10)))
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda x: math.exp(sum(a for a, _ in x) / sum(b for _, b in x))
    rng = random.Random(1); b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    print(f'{t} {name}: {len(ps)} 組 比 {e(w):.3f} [{b[100]:.3f}, {b[3899]:.3f}]')
    return g
for t in sys.argv[1:]:
    show("q1〜q3 (noswot を除く)", t, [p for p, u in T if u == t and "__" in p and not p.startswith("noswot") and T[p, t][1] == T[p, "n0"][1] == "optimal"])
    A = [p for p, u in T if u == t and (p, 'n0') in T]; ok = lambda p, u: T[p, u][1] == 'optimal'
    P = [p for p in A if ok(p, t) and ok(p, 'n0')]
    print(t, '解けた', sum(ok(p, 'n0') for p in A), '→', sum(ok(p, t) for p in A), '値の違い', [p for p in P if abs(T[p, t][2] - T[p, 'n0'][2]) > 1e-6 * max(1, abs(T[p, 'n0'][2]))])
    for v in ('', 'q1', 'q2', 'q3'): show(v or '×1', t, [p for p in P if (p.split('__') + [''])[1] == v])
    show('全部', t, P); g = show('全部 (noswot を除く)', t, [p for p in P if not p.startswith('noswot')])
    print('   ', ' '.join(f'{p}:{r:.2f}({",".join(f"{math.exp(x):.2f}" for x in g[p])})' for r, p in sorted(((math.exp(sum(v) / len(v)), p) for p, v in g.items()), reverse=True) if abs(r - 1) > .03))

# python3 r4_ana.py: P58 4T (res_r_4t.jsonl) の、f_def に対する腕ごとの (秒 + 10) の比。区間は問題で引き直す
import collections, json, math, random
T = {}
for l in open('res_r_4t.jsonl'):
    r = json.loads(l); x = r['result']; ok = x['status'] == 'optimal'
    T[r['problem'], r['seed'], r['tag']] = (x['time'] if ok else r['tl'], ok, x.get('objective'), x['status'])
for t in dict.fromkeys(k[2] for k in T):
    if t == 'f_def': continue
    P = [(p, s) for p, s, u in T if u == t and (p, s, 'f_def') in T]; L = {k: math.log((T[*k, t][0] + 10) / (T[*k, 'f_def'][0] + 10)) for k in P}
    g = collections.defaultdict(list)
    for (p, s), v in L.items(): g[p].append(v)
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda x: math.exp(sum(a for a, _ in x) / sum(b for _, b in x))
    rng = random.Random(1); b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000)); ok = lambda u: sum(T[*k, u][1] for k in P)
    print(f"{t} {len(P)} 組 ({len(g)} 問) 比 {e(w):.3f} [{b[100]:.3f}, {b[3899]:.3f}] 1.02 倍超 {sum(v > math.log(1.02) for v in L.values())}/{len(P)} 解けた {ok('f_def')} → {ok(t)}")
    for s in sorted({s for _, s in P}): v = [x for k, x in L.items() if k[1] == s]; print(f'   種 {s}: {math.exp(sum(v) / len(v)):.3f} ({len(v)} 組)')
    q = sorted(((math.exp(sum(v) / len(v)), p) for p, v in g.items()), reverse=True)
    print('   ', ' '.join(f"{p}:{r:.2f}({','.join('%.2f' % math.exp(x) for x in g[p])})" for r, p in q if abs(r - 1) > .1))
    for k in P:
        a, c = T[*k, 'f_def'], T[*k, t]
        if a[1] and c[1] and abs(a[2] - c[2]) > 1e-6 * max(1, abs(a[2])): print('   値の違い', k, a[2], c[2])
        if c[3] not in ('optimal', 'time_limit'): print('   終わり方', k, c[3])

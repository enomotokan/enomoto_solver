# 交互に測った組だけで mc11・30n20b8 の比を出す (種 1 は fd15、種 2・3 は fd13、種 4・5 は fd15)。×1・q1・q2 の種 1 は 60 秒、ほかは 120 秒
import json, math, random
g = lambda x: math.exp(sum(map(math.log, x)) / len(x)); P = {}
def ld(f, a, b, ss):
    for l in open(f):
        r = json.loads(l); p = r['problem'].split('__')[0]
        if p in ('30n20b8', 'mc11') and r['seed'] in ss and r['tag'] in (a, b): P.setdefault((p, r['seed'], r['problem']), {})[r['tag'] == b] = r
for f in ('0', '1', '2', 'q38', 's45', 'mc23'): ld(f'res15_{f}.jsonl', 'f15_0', 'f15_1', (1, 2, 3, 4, 5))
ld('res_q9s_t1.jsonl', 'fd13_0', 'fd13_1', (2, 3))
sec = lambda r: min(r['result'].get('time') or r['wall'], r['tl'])
for p, ss in (('mc11', (1,)), ('mc11', (2, 3)), ('mc11', (1, 2, 3)), ('30n20b8', (1,)), ('30n20b8', (1, 2, 3)), ('30n20b8', (4, 5)), ('30n20b8', (1, 2, 3, 4, 5))):
    q = [v for k, v in sorted(P.items()) if k[0] == p and k[1] in ss and len(v) == 2]; x = [(sec(v[1]) + 10) / (sec(v[0]) + 10) for v in q]
    random.seed(1); b = sorted(g([random.choice(x) for _ in x]) for _ in range(4000))
    c = lambda h: [sum(h(v[t]) for v in q) for t in (0, 1)]
    print(p, '種', ss, len(x), '組 %.3f [%.3f, %.3f] 遅い %d' % (g(x), b[100], b[3899], sum(t > 1 for t in x)), '1000 ノード超', c(lambda r: r['result']['nodes'] > 1000), '時間切れ', c(lambda r: r['result']['status'] != 'optimal'),
          'ノード+10 の比 %.3f' % g([(v[1]['result']['nodes'] + 10) / (v[0]['result']['nodes'] + 10) for v in q]), 'RSS %.0f→%.0f' % tuple(z / len(q) / 1024 for z in c(lambda r: r['rss_kb'])))

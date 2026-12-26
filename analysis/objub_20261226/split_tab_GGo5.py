"""objub 分解計測 1T 種 1 (GGo5) の腕ごとの表。時間/ノード、* は時間切れ。比は (t+1)/(既定 t+1) の幾何平均とブートストラップ 95% 区間。
既定は r2def があればそれ、なければ r1def (res_p58_t1_r1)。r2 は a94ba87875、r3 は 4e09c44928。"""
import json, math, random
random.seed(1)
D = {}
for f in ['res_p58_t1_r1_GGo5_raw.jsonl', 'res_split_t1_GGo5_raw.jsonl']:
    for l in open(f):
        r = json.loads(l)
        D[(r['tag'].split('_')[0][2:], r['problem'], r['seed'])] = r['result']
W = "neos-911970 timtab1 swath1 nw04 hypothyroid-k1 mzzv42z mas76 mc11 eil33-2 neos-827175 neos8 neos-860300 air03 mik-250-20-75-4 mas74 h80x6320d neos5 ns1116954 neos-3083819-nubu binkar10_1 neos17 misc07 nu25-pr12 noswot p200x1188c roll3000 30n20b8 pk1".split()
arms = ['def', 'kn', 'kcn', 'kcpn', 'kcno', 'kcpno', 'kcpnov']
print('%-18s' % '問題' + ''.join('%15s' % a for a in arms))
rat = {a: [] for a in arms}
for p in W:
    row, d = '%-18s' % p, D.get(('def', p, 1))
    for a in arms:
        r = D.get((a, p, 1))
        if r is None:
            row += '%15s' % '-'; continue
        row += '%15s' % ('%.1f/%d%s' % (r['time'], r['nodes'], '' if r['status'] == 'optimal' else '*'))
        if a != 'def':
            rat[a].append((r['time'] + 1) / (d['time'] + 1))
    print(row)
for a in arms[1:]:
    x = rat[a]
    gm = math.exp(sum(map(math.log, x)) / len(x))
    bs = sorted(math.exp(sum(math.log(random.choice(x)) for _ in x) / len(x)) for _ in range(2000))
    print('%-7s %2d 問  比 %.3f [%.3f, %.3f]' % (a, len(x), gm, bs[50], bs[1949]))
print('種 2/3')
for p in ['mas74', 'timtab1', 'swath1']:
    for s in [2, 3]:
        print(p, s, {a: (round(D[(a, p, s)]['time'], 1), D[(a, p, s)]['status'][:3]) for a in ['def', 'kcp', 'kcpn', 'kcpnov'] if (a, p, s) in D})

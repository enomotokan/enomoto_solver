# 36 問側の表: 種 1 の def と alt1 を並べる。使い方: python3 tab.py <結果.jsonl>...
import json, sys, os
H = os.path.dirname(os.path.abspath(__file__))
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if r['seed'] == 1 and r['tag'] in ('def', 'alt1'):
            R.setdefault(r['problem'], {})[r['tag']] = r['result']
opt = {}
for d in (os.path.join(H, '../../.miplib_cache'), os.path.join(H, '../../scripts/tests/.miplib_cache')):
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.endswith('.solu'):
                for l in open(os.path.join(d, f)):
                    w = l.split()
                    if len(w) > 2 and w[0] in ('=opt=', '=best='):
                        opt[w[1]] = float(w[2])
g = lambda v: '-' if v is None else f'{v:.8g}'
print('| 問題 | 最適値 | 下界 既定 | 下界 形1 | 縮み % | 解 既定 | 解 形1 | ノード 既定/形1 | 秒 既定/形1 | 下界 | 解 |')
print('|---|---|---|---|---|---|---|---|---|---|---|')
C = {'下界': {}, '解': {}}
for p, d in R.items():
    if len(d) < 2:
        continue
    a, b = d['def'], d['alt1']; o = opt.get(p)
    def j(x, y, s):
        if x is None or y is None:
            return '同' if x is y else ('良' if x is None else '悪')
        t = 1e-6 * max(1, abs(x))
        return '良' if s * (y - x) > t else '悪' if s * (y - x) < -t else '同'
    B, S = j(a['bound'], b['bound'], 1), j(a['objective'], b['objective'], -1)
    C['下界'][B] = C['下界'].get(B, 0) + 1; C['解'][S] = C['解'].get(S, 0) + 1
    q = '-' if o is None or abs(o - a['bound']) < 1e-6 * max(1, abs(o)) else f"{100 * (b['bound'] - a['bound']) / (o - a['bound']):.1f}"
    bad = ' **下界が最適値超え**' if o is not None and max(a['bound'], b['bound']) > o + 1e-5 * max(1, abs(o)) else ''
    print(f"| {p}{bad} | {g(o)} | {g(a['bound'])} | {g(b['bound'])} | {q} | {g(a['objective'])} | {g(b['objective'])} | {a['nodes']}/{b['nodes']} | {a['time']:.0f}/{b['time']:.0f} | {B} | {S} |")
print('\n', C)

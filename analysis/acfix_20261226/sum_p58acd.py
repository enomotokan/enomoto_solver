# P58 acd 対の (秒+10) 幾何平均比と問題ブートストラップ 95% CI (群 = threads × 置換)
import json, math, random, sys, os
f = sys.argv[1] if len(sys.argv) > 1 else 'analysis/acfix_20261226/res_p58acd.jsonl'
G = {}
for l in open(f):
    d = json.loads(l); r = d['result']
    p = d['problem']; base = os.path.basename(p).replace('.mps', '')
    q = 'x1'
    for s in ('_q1', '_q2'):
        if base.endswith(s): q = s[1:]; base = base[:-3]
    arm = d['tag'].split('_')[0]
    t = r['time'] if r['status'] == 'optimal' else d['tl']
    G.setdefault((d['threads'], q), {}).setdefault(base, {})[arm] = (t, r['status'] == 'optimal')
def ci(lr):
    m = sum(lr) / len(lr); bs = []
    rnd = random.Random(1)
    for _ in range(4000):
        s = [rnd.choice(lr) for _ in lr]; bs.append(sum(s) / len(s))
    bs.sort(); return math.exp(m), math.exp(bs[100]), math.exp(bs[3899])
allg = {}
for (th, q), P in sorted(G.items()):
    P = {k: v for k, v in P.items() if 'def' in v and 'acd' in v}
    lr = [math.log((v['acd'][0] + 10) / (v['def'][0] + 10)) for v in P.values()]
    sd = sum(v['def'][1] for v in P.values()); sa = sum(v['acd'][1] for v in P.values())
    m, lo, hi = ci(lr)
    print(f'{th}T {q}: n={len(lr)} 比 {m:.3f} [{lo:.3f}, {hi:.3f}] 解けた数 def {sd} / acd {sa}')
    allg.setdefault(th, []).extend(lr)
    w = sorted(P.items(), key=lambda kv: -abs(math.log((kv[1]['acd'][0] + 10) / (kv[1]['def'][0] + 10))))[:4]
    print('   大きい差: ' + ', '.join(f"{k} {v['def'][0]:.1f}->{v['acd'][0]:.1f}" for k, v in w))
for th, lr in sorted(allg.items()):
    m, lo, hi = ci(lr); print(f'{th}T 全置換: n={len(lr)} 比 {m:.3f} [{lo:.3f}, {hi:.3f}]')

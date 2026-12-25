"""子の段階的な細分 (停止2) と、今の先端の既定 (tl_tip_JJTM.jsonl, 1T・4T) を同じ秒数で比べる.

使い方: python3 cmp_tip.py steps_JJTM.jsonl tl_tip_JJTM.jsonl
子: 規則 a,b のうち良い方。最良の下界と、それに届くまでの累積秒 (畳む時間を含む、1T)。
既定: 同じ秒数の時点の下界 (タイムラインの最後の点、解き終えていれば最適値)、と 300 秒の終わりの下界。
"""
import json, sys
rows = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    if 'step' in r: rows.setdefault(r['name'], {}).setdefault(r['rule'], []).append(r)
tl = {(r['n'], r['th']): r for r in map(json.loads, open(sys.argv[2]))}
def child(rs):  # 停止2 で進め、最良とそれに届いた累積秒
    b, t, tb = -1e99, 0.0, 0.0
    for r in rs:
        t += r['time'] + r['fold_t']
        up = r['best_bound'] > b + 1e-9 * max(1, abs(b))
        if up: b, tb = r['best_bound'], t
        if not up and r['status'] != 'optimal': break
    return b, tb
def at(r, t):
    if r['status'] == 'optimal' and r['time'] <= t: return r['best_bound']
    v = [x[1] for x in r['step'] if x[0] <= t]
    return max(v) if v else None
f = lambda x: '—' if x is None else f'{x:.6g}'
print('| 問題 | 子の最良 (秒) | 既定 1T 同秒 | 既定 4T 同秒 | 既定 1T 300 秒 | 既定 4T 300 秒 | 同秒で子が上 (1T/4T) |')
print('|---|---|---|---|---|---|---|')
for p, d in rows.items():
    if (p, '1') not in tl: continue
    b, t = max((child(rs) for rs in d.values()), key=lambda x: (x[0], -x[1]))
    c = [at(tl[(p, th)], max(t, 1e-9)) for th in ('1', '4')]
    e = [tl[(p, th)]['best_bound'] for th in ('1', '4')]
    w = '/'.join('○' if x is None or b > x + 1e-6 * max(1, abs(x)) else '×' for x in c)
    print(f'| {p} | {f(b)} ({t:.0f}) | {f(c[0])} | {f(c[1])} | {f(e[0])} | {f(e[1])} | {w} |')

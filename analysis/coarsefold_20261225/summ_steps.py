"""steps_*.jsonl を問題・規則ごとの表にまとめる.

使い方: python3 summ_steps.py steps_JJTM.jsonl > sum_steps_JJTM.md
既定の根 (steps_ref.json の root, 切除後) と子の best_bound を比べる (最小化に揃えた値).
"""
import json, sys
ref = json.load(open(__file__.rsplit('/', 1)[0] + '/steps_ref.json'))
rows, order = {}, []
for l in open(sys.argv[1]):
    r = json.loads(l)
    if 'step' not in r: continue
    k = (r['name'], r['rule'])
    if k not in rows: order.append(k)
    rows.setdefault(k, []).append(r)
print('| 問題 | 規則 | 既定の根 | 段: 列数/元列数 子の下界 (秒, 状態) | 既定の根を超えた最初の段 (累積秒) |')
print('|---|---|---|---|---|')
for k in order:
    p, ru = k; R = ref[p]; rt = R['root']; sg = 1 if R['sense'] == 'minimize' else -1
    cells, first, acc = [], '—', 0.0
    for r in rows[k]:
        acc += r['time'] + r['fold_t']
        bb = r['best_bound']
        cells.append(f"{r['step']}: {r['Q']}/{r['n']} {bb:.6g} ({r['time']:.0f}, {r['status'][:3]})")
        if first == '—' and bb is not None and sg * (bb - rt) > 1e-6 * max(1, abs(rt)):
            first = f"{r['step']} ({acc:.0f} 秒)"
    if not rows[k][-1].get('picks', 1): cells.append('候補無しで停止')
    print(f"| {p} | {ru} | {rt:.6g} | {'<br>'.join(cells)} | {first} |")

"""steps_*.jsonl の記録から、段の止め方を比べる (計測はしない).

固定: 記録した全段。
停止1: その段で下界が伸びなければ止める。
停止2: 時間切れの段で下界が伸びなければ止める (最適まで解けた段の横ばいは続ける)。
各行: 段数、子を解いた合計秒、最良の下界、固定の最良より悪くなれば「損」。
"""
import json, sys
ref = json.load(open(__file__.rsplit('/', 1)[0] + '/steps_ref.json'))
rows = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    if 'step' in r: rows.setdefault((r['name'], r['rule']), []).append(r)
def run(rs, rule):
    b, t, k = -1e99, 0.0, 0
    for r in rs:
        t += r['time'] + r['fold_t']; k += 1
        up = r['best_bound'] > b + 1e-9 * max(1, abs(b))
        b = max(b, r['best_bound'])
        if not up and (rule == 1 or r['status'] != 'optimal'): break
    return k, t, b
print('| 問題 | 規則 | 固定 段/秒/最良 | 停止1 段/秒/最良 | 停止2 段/秒/最良 |')
print('|---|---|---|---|---|')
for (p, ru), rs in rows.items():
    best = max(r['best_bound'] for r in rs); tot = sum(r['time'] + r['fold_t'] for r in rs)
    c = [f"{len(rs)}/{tot:.0f}/{best:.6g}"]
    for rule in (1, 2):
        k, t, b = run(rs, rule)
        c.append(f"{k}/{t:.0f}/{b:.6g}" + (' 損' if b < best - 1e-9 * max(1, abs(best)) else ''))
    print(f"| {p} | {ru} | " + ' | '.join(c) + ' |')

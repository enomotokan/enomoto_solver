"""res.jsonl を問題×設定でまとめる: 時間 (未解決は打ち切り秒)、目的値、LCG の呼び出し回数、最後の q と LCG 秒。"""
import json, re, sys, collections
rows = {}
for l in open('res.jsonl'):
    r = json.loads(l)
    rows[(r['problem'], r['threads'], r['cfg'], r['seed'])] = r
keys = sorted({(p, t) for p, t, _, _ in rows}, key=lambda x: (x[0], x[1]))
cfgs = ['def', 'p', 'm', 'pi']
def cell(r):
    if r is None: return '-'
    res = r['result']; st = res['status']
    t = res['time']
    s = f"{t:.0f}" if st in ('optimal', 'infeasible') else f">{r['tl']:.0f}"
    if st not in ('optimal', 'infeasible'):
        o = res.get('objective'); s += f"({o:g})" if o is not None else '(-)'
    if r['cfg'] != 'def':
        last = r['bank_last'][-1] if r['bank_last'] else ''
        m = re.search(r'q ([\d.]+).*LCG ([\d.]+)s of', last)
        s += f" n{r['bank_n']}" + (f" q{float(m.group(1)):.2f} L{float(m.group(2)):.1f}s" if m else '')
    return s
print('| 問題 | T | 種 | ' + ' | '.join(cfgs) + ' |')
print('|' + '---|' * (3 + len(cfgs)))
for p, t in keys:
    for s in (1, 2, 3):
        print(f'| {p} | {t} | {s} | ' + ' | '.join(cell(rows.get((p, t, c, s))) for c in cfgs) + ' |')

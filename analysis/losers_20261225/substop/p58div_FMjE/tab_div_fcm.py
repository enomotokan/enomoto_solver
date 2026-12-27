# res_div_fcm.jsonl (P58 で分かれる 39 問、種 1・2、300 秒、1T) の既定と 1fcm の比べ
# 使い方: python3 tab_div_fcm.py [res_div_fcm.jsonl]
import json, math, sys
fn = sys.argv[1] if len(sys.argv) > 1 else 'res_div_fcm.jsonl'
R = {}
for l in open(fn):
    d = json.loads(l); r = d['result']
    R[(d['tag'][:3], d['problem'], d['seed'])] = r
probs = sorted({k[1] for k in R})
rows = []
for p in probs:
    for s in (1, 2):
        a, b = R.get(('def', p, s)), R.get(('fcm', p, s))
        if not a or not b: continue
        ra = (b['time'] + 10) / (a['time'] + 10)
        rows.append((p, s, a, b, ra))
def gm(xs): return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float('nan')
print('問題 種 | 既定 状態 秒 目的値 | 1fcm 状態 秒 目的値 | 比')
for p, s, a, b, ra in rows:
    print(f"{p:22s} {s} | {a['status'][:4]} {a['time']:6.1f} {a['objective']!s:>14.14} | {b['status'][:4]} {b['time']:6.1f} {b['objective']!s:>14.14} | {ra:5.2f}")
print()
print('組の数', len(rows))
print('(秒+10) 比の幾何平均 全部', round(gm([r[4] for r in rows]), 3))
for s in (1, 2):
    print(f'  種 {s}', round(gm([r[4] for r in rows if r[1] == s]), 3))
both = [r for r in rows if r[2]['status'] == 'optimal' and r[3]['status'] == 'optimal']
print('両方解けた組だけ', len(both), round(gm([r[4] for r in both]), 3))
for tg, i in (('既定', 2), ('1fcm', 3)):
    print(f'{tg} の解けた数', sum(r[i]['status'] == 'optimal' for r in rows))
print('片方だけ解けた組:')
for p, s, a, b, ra in rows:
    if (a['status'] == 'optimal') != (b['status'] == 'optimal'):
        print(f'  {p} 種 {s}: 既定 {a["status"]} / 1fcm {b["status"]}')
print('両方時間切れの目的値 (最小化として、良い方):')
for p, s, a, b, ra in rows:
    if a['status'] != 'optimal' and b['status'] != 'optimal':
        oa, ob = a['objective'], b['objective']
        w = '同じ' if oa == ob else ('1fcm' if (ob is not None and (oa is None or ob < oa)) else '既定')
        print(f'  {p} 種 {s}: 既定 {oa} / 1fcm {ob} → {w}')
print('比が 1.25 より大きいか 0.8 より小さい組:')
for p, s, a, b, ra in sorted(rows, key=lambda r: r[4]):
    if ra > 1.25 or ra < 0.8: print(f'  {p} 種 {s}: {ra:.2f} ({a["time"]:.1f} → {b["time"]:.1f})')

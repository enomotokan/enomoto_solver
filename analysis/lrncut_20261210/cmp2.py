"""LRNCUT 段 2 の比べ: python3 cmp2.py res2_4t.jsonl b4 c4 s4"""
import json, math, sys
solu = {}
for l in open('../../scripts/miplib2017-v31.solu'):
    t = l.split()
    if len(t) >= 3 and t[0] == '=opt=': solu[t[1]] = float(t[2])
R = {}
lrn = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R[(r['problem'], r['tag'])] = r
    ks = [k for k in r['keep'] if 'LRNCUT round' in k]
    if ks: lrn[(r['problem'], r['tag'])] = ks[-1].split(': ', 1)[1]
tags = sys.argv[2:]; base = tags[0]
probs = sorted({p for p, _ in R})
def t(r): s = r['result']; return s['time'] if s['status'] in ('optimal', 'infeasible') else r['tl']
for tg in tags:
    rs = [R[(p, tg)] for p in probs if (p, tg) in R]
    solved = sum(r['result']['status'] in ('optimal', 'infeasible') for r in rs)
    bad = [r['problem'] for r in rs if r['problem'] in solu and r['result']['status'] == 'optimal' and abs(r['result']['objective'] - solu[r['problem']]) > 1e-6 * max(1, abs(solu[r['problem']]))]
    sg = math.exp(sum(math.log(t(r) + 1) for r in rs) / len(rs)) - 1
    both = [p for p in probs if (p, tg) in R and (p, base) in R and R[(p, base)]['result']['status'] in ('optimal', 'infeasible') and R[(p, tg)]['result']['status'] in ('optimal', 'infeasible')]
    ratio = math.exp(sum(math.log((t(R[(p, tg)]) + 1) / (t(R[(p, base)]) + 1)) for p in both) / max(1, len(both)))
    print(f"{tg}: 問題 {len(rs)} 解けた {solved} 誤答 {bad} 時間の幾何平均(+1) {sg:.2f}s 両方解けた {len(both)} 問での {base} との比 {ratio:.3f}")
print("LRNCUT で選ばれたカットがあった問題 (最後の周の数え) と時間・根の下界:")
for p in probs:
    for tg in tags[1:]:
        s = lrn.get((p, tg), '')
        if s and 'chosen 0,' not in s:
            a, b = R[(p, base)], R[(p, tg)]
            print(f"  {p} {tg}: {s} | {base} {a['result']['status']} {t(a):.1f}s 根 {a['result'].get('root_bound')} | {tg} {b['result']['status']} {t(b):.1f}s 根 {b['result'].get('root_bound')}")

# 8 問の 4T (種 1・2) から、2 種とも 1.3 倍以上の問題を選び、種 3〜6 の仕事を作る (next.md 6.2 の末尾の線)
import json
rs = [json.loads(l) for l in open('res_n_tl4.jsonl')]
jobs = json.load(open('jobs_n_tl4.json'))
T = {(r['tag'], r['problem'], r['seed']): (r['result']['status'] == 'optimal', r['result']['time']) for r in rs}
arms, probs = {}, []
for p, s, lim, tag, env in jobs:
    arms[tag] = env
    if p not in probs: probs.append(p)
def heavy(p, tag, s):
    b, a = T[('n04', p, s)], T[(tag, p, s)]
    if b[0] and not a[0]: return True
    return b[0] and (a[1] + 10) / (b[1] + 10) >= 1.3
sel = {p: [t for t in ('nA4', 'nB4') if all(heavy(p, t, s) for s in (1, 2))] for p in probs}
sel = {p: v for p, v in sel.items() if v}
print(sel)
out = [[p, s, 900, t, arms[t]] for s in (3, 4, 5, 6) for p in sel for t in ('n04', 'nA4', 'nB4')]
json.dump(out, open('jobs_n_tl4b.json', 'w'))
print(len(out), '走')

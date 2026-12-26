"""記録を judge.py で判定し直し、型ごとに 問数・真の値が決まった数・誤りを数える。

MF_TRUE_EXTRA=表.json python3 rejudge.py 真の値.jsonl 記録.jsonl...
solviol は記録のものを残す。誤りの行は全部出す。
"""
import collections, json, sys
from judge import judge
T = {r['name']: r for r in map(json.loads, open(sys.argv[1]))}
for f in sys.argv[2:]:
    c = collections.defaultdict(collections.Counter)
    for l in open(f):
        r = json.loads(l); n = r['name']; h = T.get(n)
        if h is None: continue
        tv, known, bad = judge(n, h, r); bad += [b for b in r.get('bad', []) if b == 'solviol']
        t = n.rsplit('_', 1)[0]; k = c[t]; k['n'] += 1; k['known'] += known; k['err'] += bool(bad)
        if bad: print(f'  {f} {n} th{r["th"]} s{r["seed"]} {r["status"]} obj {r.get("objective")} bound {r.get("bound")} true {tv} HiGHS {h["status"]} {h.get("objective")}/{h.get("bound")} {bad}')
    print(f, ' '.join(f'{t}:{k["err"]}/{k["known"]}/{k["n"]}' for t, k in sorted(c.items())), '(誤り/真の値が決まった/問数)')

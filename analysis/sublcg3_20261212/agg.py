"""3 つの組の集計 (問題ごとの PI の差・解の有無・P58 の時間比と目的値の食い違い・rnal の腕の選びと勝ち): python analysis/sublcg3_20261212/agg.py (リポジトリの根で)。引数に種を並べるとその種だけ (例: agg.py 1 2)。全体の数は analysis/primalset_20261211/summ.py analysis/sublcg3_20261212/res_s*.jsonl --base def_t4"""
import json, glob, math, re, sys
from collections import defaultdict
sys.path.insert(0, 'analysis/primalset_20261211')
import summ
SEEDS = {int(a) for a in sys.argv[1:]}
R = defaultdict(dict)
for f in glob.glob('analysis/sublcg3_20261212/res_s*.jsonl'):
    for l in open(f):
        r = json.loads(l)
        if SEEDS and r['seed'] not in SEEDS: continue
        R[(r['set'], r['problem'], r['cfg'][:-3], r['cfg'][-2:], r['seed'])] = r
# ps: 問題ごとの PI と解の有無
print("== ps 問題ごと (PI の種平均, def/slc/rnal)")
pis = defaultdict(lambda: defaultdict(list))
for (s, p, a, t, sd), r in R.items():
    if s != 'ps': continue
    x = r['result']
    try: pi = summ.pi(x.get('trace') or [], p, r.get('tl', 600))
    except Exception: pi = None
    pis[p][a].append((sd, pi, x.get('status'), x.get('objective')))
diff = []
for p, d in sorted(pis.items()):
    if len(d) < 3: continue
    v = [[e[1] for e in d[a]] for a in ('def', 'slc', 'rnal')]
    if any(None in x or not x for x in v) or len({len(x) for x in v}) > 1: continue
    v = [sum(x) / len(x) for x in v]
    if max(v) - min(v) > 0.02: diff.append((p, v, ["/".join(e[2][:4] for e in sorted(d[a])) for a in ('def','slc','rnal')]))
for p, v, st in diff: print(f"{p:30s} " + " ".join(f"{x:.3f}" for x in v), st)
for p, d in pis.items():
    for sd in sorted({e[0] for a in d for e in d[a]}):
        o = {a: [e[3] for e in d[a] if e[0] == sd] for a in d}
        o = {a: v[0] if v else None for a, v in o.items()}
        if any(v is None for v in o.values()) and not all(v is None for v in o.values()): print("解の有無が違う:", p, "種", sd, o)
# p58 時間比
print("== p58")
for t in ('t1', 't4'):
    for a in ('slc', 'rnal'):
        lr = []; solved = defaultdict(int); mism = 0
        for (s, p, aa, tt, sd), r in R.items():
            if s != 'p58' or tt != t or aa != 'def': continue
            o = R.get((s, p, a, t, sd))
            if not o: continue
            x0, x1 = r['result'], o['result']
            lr.append(math.log((x1['time'] + 1) / (x0['time'] + 1)))
            solved['def'] += x0['status'] == 'optimal'; solved[a] += x1['status'] == 'optimal'
            if x0['status'] == x1['status'] == 'optimal' and abs(x0['objective'] - x1['objective']) > 1e-6 * max(1, abs(x0['objective'])): mism += 1
        n = len(lr); m = sum(lr) / n; sd_ = (sum((y - m) ** 2 for y in lr) / (n - 1)) ** .5
        print(f"{t} {a}/def 時間比 {math.exp(m):.3f} [{math.exp(m-1.96*sd_/n**.5):.3f}, {math.exp(m+1.96*sd_/n**.5):.3f}] n {n} 解けた def {solved['def']} {a} {solved[a]} 目的値の食い違い {mism}")
# 腕の選びと勝ち
print("== rnal の腕の選び・勝ち (合計)")
tot = defaultdict(lambda: defaultdict(int))
for (s, p, a, t, sd), r in R.items():
    if a != 'rnal': continue
    for line in r['result'].get('sublcg', []):
        k = line.split()[2].rstrip(':')
        for m_ in re.finditer(r'(pick|win)-(\w+) (\d+)', line): tot[(s, k)][m_.group(1) + '-' + m_.group(2)] += int(m_.group(3))
for k, d in sorted(tot.items()): print(k, dict(d))

"""3 つの組 (def・slc・slp) の集計 (問題ごとの PI の差・解の有無・P58 の時間比と目的値の食い違い・前段の数え・最大 RSS): python analysis/sublcg4_20261213/agg.py (リポジトリの根で)。引数に種を並べるとその種だけ (例: agg.py 1)。全体の数は analysis/primalset_20261211/summ.py analysis/sublcg4_20261213/res_s*.jsonl --base def_t4"""
import json, glob, math, re, sys
from collections import defaultdict
sys.path.insert(0, 'analysis/primalset_20261211')
import summ
SEEDS = {int(a) for a in sys.argv[1:]}
R = defaultdict(dict)
for f in glob.glob('analysis/sublcg4_20261213/res_s*.jsonl'):
    for l in open(f):
        r = json.loads(l)
        if SEEDS and r['seed'] not in SEEDS: continue
        R[(r['set'], r['problem'], r['cfg'][:-3], r['cfg'][-2:], r['seed'])] = r
# ps: 問題ごとの PI と解の有無
print("== ps 問題ごと (PI の種平均, def/slc/slp)")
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
    v = [[e[1] for e in d[a]] for a in ('def', 'slc', 'slp')]
    if any(None in x or not x for x in v) or len({len(x) for x in v}) > 1: continue
    v = [sum(x) / len(x) for x in v]
    if max(v) - min(v) > 0.02: diff.append((p, v, ["/".join(e[2][:4] for e in sorted(d[a])) for a in ('def','slc','slp')]))
for p, v, st in diff: print(f"{p:30s} " + " ".join(f"{x:.3f}" for x in v), st)
for p, d in pis.items():
    for sd in sorted({e[0] for a in d for e in d[a]}):
        o = {a: [e[3] for e in d[a] if e[0] == sd] for a in d}
        o = {a: v[0] if v else None for a, v in o.items()}
        if any(v is None for v in o.values()) and not all(v is None for v in o.values()): print("解の有無が違う:", p, "種", sd, o)
# p58 時間比
print("== p58")
for t in ('t1', 't4'):
    for a in ('slc', 'slp'):
        lr = []; solved = defaultdict(int); mism = 0
        for (s, p, aa, tt, sd), r in R.items():
            if s != 'p58' or tt != t or aa != 'def': continue
            o = R.get((s, p, a, t, sd))
            if not o: continue
            x0, x1 = r['result'], o['result']
            lr.append(math.log((x1['time'] + 1) / (x0['time'] + 1)))
            solved['def'] += x0['status'] == 'optimal'; solved[a] += x1['status'] == 'optimal'
            if x0['status'] == x1['status'] == 'optimal' and abs(x0['objective'] - x1['objective']) > 1e-6 * max(1, abs(x0['objective'])): mism += 1
        n = len(lr)
        if n < 2: continue
        m = sum(lr) / n; sd_ = (sum((y - m) ** 2 for y in lr) / (n - 1)) ** .5
        print(f"{t} {a}/def 時間比 {math.exp(m):.3f} [{math.exp(m-1.96*sd_/n**.5):.3f}, {math.exp(m+1.96*sd_/n**.5):.3f}] n {n} 解けた def {solved['def']} {a} {solved[a]} 目的値の食い違い {mism}")
# 前段の数え (腕ごとの合計、集合・組ごと)
print("== 前段の数え (合計)")
tot = defaultdict(lambda: defaultdict(int))
for (s, p, a, t, sd), r in R.items():
    if a == 'def': continue
    for line in r['result'].get('sublcg') or []:
        k = line.split()[2].rstrip(':')
        for m_ in re.finditer(r'([a-z-]+) (\d+)', line.split(':', 1)[1]): tot[(s, a, k)][m_.group(1)] += int(m_.group(2))
for k, d in sorted(tot.items()):
    print(k, {n: d[n] for n in ('calls', 'no-assumption', 'sat', 'repaired', 'empty', 'dropped', 'passed', 'tightened', 'rows', 'imported', 'sub-found', 'ms') if n in d})
# ヒューリスティクスごとのサブ MIP (SUBMIP stat の行の合計。組ごと、集合ごと)。組の間で近傍は揃っていないので、合計の目安
print("== ヒューリスティクスごとのサブ MIP (合計)")
hs = defaultdict(lambda: defaultdict(float))
for (s, p, a, t, sd), r in R.items():
    for line in r['result'].get('submip') or []:
        lab, body = line[len('SUBMIP stat '):].rsplit(': ', 1)
        for m_ in re.finditer(r'([a-z-]+) ([0-9.]+)', body): hs[(s, lab, a)][m_.group(1)] += float(m_.group(2))
labs = sorted({(s, l) for (s, l, a) in hs})
for s, l in labs:
    for a in ('def', 'slc', 'slp'):
        d = hs.get((s, l, a))
        if not d: continue
        print(f"{s:4s} {l[:40]:40s} {a:4s} calls {d['calls']:6.0f} found {d['found']:5.0f} nodes {d['nodes']:9.0f} lps {d['lps']:9.0f} lpit {d['lpit']:11.0f} lp-s {d['lp-ms']/1e3:8.1f} s {d['ms']/1e3:8.1f}"
              + (f" | front {d['front']:5.0f} front-s {d['front-ms']/1e3:6.1f} dropped {d['dropped']:5.0f} fixed {d['fixed']:8.0f} ranged {d['ranged']:7.0f} rows {d['rows']:7.0f}" if d.get('front') else ''))
# 最大 RSS (問題ごとの比 slc/def・slp/def の幾何平均と、比の大きい問題)
print("== 最大 RSS")
for s in ('ps', 'p58'):
    for a in ('slc', 'slp'):
        lr = []; big = []
        for (s_, p, aa, t, sd), r in R.items():
            if s_ != s or aa != 'def': continue
            o = R.get((s, p, a, t, sd))
            if not o or not r.get('max_rss_mb') or not o.get('max_rss_mb'): continue
            q = o['max_rss_mb'] / r['max_rss_mb']; lr.append(math.log(q))
            if q > 1.2 and o['max_rss_mb'] > 500: big.append((p, t, sd, r['max_rss_mb'], o['max_rss_mb']))
        if lr: print(f"{s} {a}/def RSS 比 {math.exp(sum(lr)/len(lr)):.3f} n {len(lr)}", "1.2 倍を越えた問題:", big)
print("== memory_limit")
for (s, p, a, t, sd), r in sorted(R.items()):
    if r['result'].get('status') == 'memory_limit': print(s, p, a, t, sd, r.get('max_rss_mb'))

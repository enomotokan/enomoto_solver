# plan1 の集計 (5 節): 解けた数・時間の比 (ed 比、幾何平均)・値の食い違い・前処理の秒 (PRELCG P の列挙の秒) の延び・根の LP の変わった問題
import json, math, re, sys, collections
R = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    d = json.loads(l); R[d['problem']][d['tag']] = d
tags = ['ed', 'eb', 'ebo']
def solved(d): return d['result'].get('status') in ('optimal', 'infeasible')
def t(d): return min(max(d['result'].get('time') or 60, 0.01), 60) if solved(d) else 60
g = lambda x: math.exp(sum(map(math.log, x)) / len(x)) if x else float('nan')
P = [p for p in R if all(k in R[p] for k in tags)]
print('problems', len(P), {k: sum(solved(R[p][k]) for p in P) for k in tags})
for k in ['eb', 'ebo']:
    rs = [t(R[p][k]) / t(R[p]['ed']) for p in P]
    rs1 = [t(R[p][k]) / t(R[p]['ed']) for p in P if max(t(R[p][k]), t(R[p]['ed'])) > 1]
    rsp = [(t(R[p][k]) + 1) / (t(R[p]['ed']) + 1) for p in P]
    print(k, 'time', round(g(rs), 3), '>1s', round(g(rs1), 3), len(rs1), '(+1s)', round(g(rsp), 3))
for p in P:
    objs = [R[p][k]['result'].get('objective') for k in tags if R[p][k]['result'].get('status') == 'optimal']
    if objs and max(objs) - min(objs) > 1e-6 * max(1, abs(objs[0])): print('MISMATCH', p, objs)
    st = [solved(R[p][k]) for k in tags]
    if len(set(st)) > 1: print('onlysome', p, [(k, round(t(R[p][k]), 1)) for k in tags])
def enum_secs(d):
    # PRELCG P の巡ごとの「so far ... enumeration X」の最後の値の和 (呼び出しごと)
    s = 0.0; last = None
    for l in d['keep']:
        m = re.search(r'PRELCG P pass (\d+):.*enumeration ([0-9.]+)s', l)
        if m:
            if m.group(1) == '1' and last is not None: s += last
            last = float(m.group(2))
    return s + (last or 0.0)
def rootlp(d):
    for l in d['keep']:
        m = re.match(r'MIP: root LP (-?[0-9.e+-]+)', l)
        if m: return float(m.group(1))
print('--- big time diffs (>1.5x, >2s)')
for p in sorted(P):
    a = [t(R[p][k]) for k in tags]
    if max(a) > 2 and max(a) / max(min(a), 0.01) > 1.5: print(p, [round(x, 1) for x in a])
print('--- enumeration secs (eb/ebo > ed + 0.2s)')
for p in sorted(P):
    e = [enum_secs(R[p][k]) for k in tags]
    if max(e[1:]) > e[0] + 0.2: print(p, [round(x, 2) for x in e], 'time', [round(t(R[p][k]), 1) for k in tags])
print('--- root LP changed')
for p in sorted(P):
    v = [rootlp(R[p][k]) for k in tags]
    if None not in v and max(v) - min(v) > 1e-6 * max(1, abs(v[0])): print(p, v)

"""EQLIT の計測のまとめ (python analysis/eqlit_20261209/summ.py 結果.jsonl [...])。A (PRELCG=A) と Aeq (A + EQLIT=1) を
スレッド数ごとに比べる: 状態・目的値の食い違い、解けた数、両方最適の問題の秒の幾何平均比 (Aeq / A、0.1 秒で下を切る)、
EQLIT の通算 (同値・書き直した節・消した節・置いた行・手数)、学び直し (LCGDUP の n の 1〜8 列の和)、主のスレッドの手間 (TICKS の prop)。"""
import json, math, re, sys
from collections import defaultdict

rows = []
for f in sys.argv[1:]:
    rows += [json.loads(l) for l in open(f) if l.strip()]
R = {}
for r in rows:
    R[(r['problem'], r['threads'], r['tag'])] = r


def eqlit(r):
    t = defaultdict(int)
    for k in r.get('keep', []):
        if k.startswith('MIP: EQLIT {'):
            for a, b in json.loads(k[len('MIP: EQLIT '):]).items():
                t[a] += b
    return t


def relearn(r):
    n = 0; tot = 0
    for k in r.get('keep', []):
        if k.startswith('LCGDUP: '):
            m = re.search(r'"n": (\[\[[^"]*\]\])', k)
            for row in (json.loads(m.group(1)) if m else []):
                n += sum(row[1:9]); tot += sum(row[0:9])
    return n, tot


def prop(r):
    for k in r.get('keep', []):
        m = re.search(r'MIP: TICKS cpu [\d.]+ total \d+ .*?prop (\d+)', k)
        if m:
            return int(m.group(1))
    return None


for t in sorted({k[1] for k in R}):
    probs = sorted({k[0] for k in R if k[1] == t and (k[0], t, 'A') in R and (k[0], t, 'Aeq') in R})
    if not probs:
        continue
    solved = {'A': 0, 'Aeq': 0}
    diff = []; lr = []; lr_hit = []
    E = defaultdict(int); fired = []; rl = {'A': [0, 0], 'Aeq': [0, 0]}; pr = {'A': [], 'Aeq': []}
    for p in probs:
        a, b = R[(p, t, 'A')]['result'], R[(p, t, 'Aeq')]['result']
        for g, x in (('A', a), ('Aeq', b)):
            solved[g] += x.get('status') == 'optimal'
            n, tot = relearn(R[(p, t, g)]); rl[g][0] += n; rl[g][1] += tot
        e = eqlit(R[(p, t, 'Aeq')])
        for k, v in e.items():
            E[k] += v
        hit = e.get('runs', 0) > 0
        if e.get('equiv', 0) > 0 or e.get('fixed', 0) > 0:
            fired.append((p, e.get('equiv', 0), e.get('fixed', 0), e.get('clauses_rewritten', 0)))
        if a.get('status') != b.get('status') or (a.get('objective') is not None and b.get('objective') is not None and abs(a['objective'] - b['objective']) > 1e-6 * max(1.0, abs(a['objective']))):
            diff.append((p, a.get('status'), a.get('objective'), b.get('status'), b.get('objective'), 'EQLIT ran' if hit else 'EQLIT did not run'))
        if a.get('status') == 'optimal' and b.get('status') == 'optimal':
            v = math.log(max(b['time'], 0.1) / max(a['time'], 0.1))
            lr.append(v)
            if e.get('equiv', 0) > 0 or e.get('fixed', 0) > 0:
                lr_hit.append((p, round(a['time'], 1), round(b['time'], 1)))
        pa, pb = prop(R[(p, t, 'A')]), prop(R[(p, t, 'Aeq')])
        if pa is not None and pb is not None and (e.get('equiv', 0) > 0):
            pr['A'].append(pa); pr['Aeq'].append(pb)
    print(f"== {t}T: {len(probs)} problems, solved A {solved['A']} / Aeq {solved['Aeq']}; both optimal {len(lr)}, geometric mean time ratio Aeq / A {math.exp(sum(lr) / len(lr)) if lr else float('nan'):.3f}")
    print("  status / objective differences:", diff)
    print("  EQLIT totals:", dict(E))
    print("  problems with equivalences or fixings (problem, equiv, fixed, clauses rewritten):", fired)
    print("  both optimal among them (problem, A secs, Aeq secs):", lr_hit)
    print("  relearned clauses (LCGDUP columns 1-8) / all learned: A %d / %d, Aeq %d / %d" % (rl['A'][0], rl['A'][1], rl['Aeq'][0], rl['Aeq'][1]))
    if pr['A']:
        print("  main thread prop ticks on problems with equivalences: A %d, Aeq %d" % (sum(pr['A']), sum(pr['Aeq'])))

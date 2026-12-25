"""bounds.py の結果をまとめる: python summ.py bnd.jsonl。値は最小化の形。余分 = (畳んだ下界 − 既定の根の下界) / (最適値 − 既定の根の下界)"""
import json, os, sys, collections
R = os.path.dirname(os.path.abspath(__file__)); ref = {}
for l in open(R + '/../instsets_20261203/raw/miplib2017-v37.solu'):
    t = l.split()
    if len(t) >= 2: ref[t[1]] = (t[0].strip('='), float(t[2]) if len(t) > 2 else None)
D = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l); D[r['n']][r['arm']] = r
C = collections.defaultdict(list); err = []
for n, a in D.items():
    if 'end' not in a: continue
    d = a['def']; s = -1.0 if 'max' in str(d.get('sense', '')).lower() else 1.0
    k, z = ref.get(n, ('unkn', None)); z = None if z is None else s * z
    db = d.get('best_bound'); db = None if db is None else s * db
    row = {}
    for arm in ('of', 'pf'):
        b = a.get(arm)
        if not b: continue
        v = b.get('best_bound'); row[arm] = (b['status'], v, b.get('time'))
        if z is not None and k == 'opt' and (b['status'] == 'infeasible' or v is not None and v > z + 1e-6 * (1 + abs(z))): err.append((n, arm, b['status'], v, z))
    vs = [(-1e300 if v is None else v) if st != 'infeasible' else float('inf') for st, v, _ in row.values()]
    tag = 'def時間切れ ' if d['status'] == 'time_limit' else ''
    if not vs: C[tag + '畳んだ形なし'].append((n, d['status'])); continue
    v = max(vs); info = (n, 'def', d['status'], db, round(d.get('time', 0), 1), row, k, z)
    if d['status'] in ('optimal', 'infeasible'): C[tag + '既定が根で解いた'].append(info); continue
    if db is None: C['既定の下界なし'].append(info); continue
    tol = 1e-6 * (1 + abs(db)); g = None if z is None else z - db
    if v > db + tol:
        q = (v - db) / g if g and g > tol else None
        C[tag + ('上 (5% 以上)' if q is not None and q >= .05 else '上 (5% 未満)' if q is not None else '上 (最適値なし)')].append(info + ('余分 %.3f' % q if q is not None else '-',))
    elif v < db - tol: C[tag + '下'].append(info)
    else: C[tag + '同じ'].append(info)
print('済み', sum('end' in a for a in D.values()), {k: len(v) for k, v in C.items()}, '最適値を越えた誤り', err)
for k, v in C.items():
    print(k)
    for i in v: print('   ', *i)

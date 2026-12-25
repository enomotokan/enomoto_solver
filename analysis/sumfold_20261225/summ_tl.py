"""timeline.py の結果 (既定と子を同じ 300 秒) をまとめる: python summ_tl.py tl_JJTM.jsonl
値は最小化の形。既定の根 = 既定の root_bound (根のカット後)、既定の終わり = 300 秒の best_bound。子は root_bound (子の根のカット後) と best_bound。
「上」は子の値が既定の比べる相手を相対 1e-6 より越えたもの。下界が最適値を越えたものは「誤り」に出す。"""
import json, os, sys, collections
R = os.path.dirname(os.path.abspath(__file__)); ref = {}
for l in open(R + '/../instsets_20261203/raw/miplib2017-v37.solu'):
    t = l.split()
    if len(t) >= 2: ref[t[1]] = (t[0].strip('='), float(t[2]) if len(t) > 2 else None)
D = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l); D[r['n']][r['arm']] = r


def mn(r, k, s):
    if r.get('status') == 'infeasible' and k == 'best_bound': return float('inf')
    v = r.get(k); return None if v is None else s * v


def f(v): return '-' if v is None else 'inf' if v == float('inf') else '%.6g' % v


up = lambda a, b: a is not None and b is not None and a > b + 1e-6 * (1 + abs(b) if abs(b) < 1e300 else 1)
print('| 問題 | 子の腕 | 既定の根 | 既定 300 秒 (状態) | 子の根 | 子 300 秒 (状態) | 最適 | 子の根 > 既定の根 | 子の終わり > 既定の終わり |')
print('|---|---|---|---|---|---|---|---|---|')
err = []; cnt = collections.Counter()
for n, a in D.items():
    d = a.get('def')
    if not d: continue
    s = -1.0 if 'max' in str(d.get('sense', '')).lower() else 1.0
    k, z = ref.get(n, ('unkn', None)); z = None if z is None else s * z
    dr, de = mn(d, 'root_bound', s), mn(d, 'best_bound', s)
    for arm, c in a.items():
        if arm == 'def': continue
        cr, ce = mn(c, 'root_bound', 1.0), mn(c, 'best_bound', 1.0)
        for v in (cr, ce):
            if k == 'opt' and z is not None and v is not None and v > z + 1e-6 * (1 + abs(z)): err.append((n, arm, v, z))
        a1, a2 = up(cr, dr), up(ce, de); cnt['根で上'] += a1; cnt['終わりで上'] += a2; cnt['組'] += 1
        print(f"| {n} | {arm} | {f(dr)} | {f(de)} ({d.get('status')}) | {f(cr)} | {f(ce)} ({c.get('status')}) | {f(z)}{'' if k == 'opt' else ' (' + k + ')'} | {'上' if a1 else ''} | {'上' if a2 else ''} |")
print()
print('組', cnt['組'], '子の根が既定の根より上', cnt['根で上'], '子の終わりが既定の終わりより上', cnt['終わりで上'], '下界が最適値を越えた誤り', err)

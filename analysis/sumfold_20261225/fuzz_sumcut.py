"""試作 ENOMOTO_MIP_SUMCUT (P6) の fuzz: 対称な乱数の小さな MIP で、札なし・HiGHS と最適値・状態が同じか、根の下界が最適値を超えないかを確かめる。

python fuzz_sumcut.py 行を戻した走りの数 [開始の種] [札の並び (カンマ区切り)] [スレッド数]     (PYTHONPATH は試す版の enomoto_solver)
問題は fuzz_pull.py の blocks (消せる列つき) が 9 割。既定の畳み (ENOMOTO_MIP_FOLD) が先に働くと試作が動かないので切る。
`x` は子のカットを終わりまで、`y` は子を先に回す。根の下界は 1 ノードの走りで見る (戻した行が解を切れば、下界か最適値がずれる)。
"""
import json, os, random, re, subprocess, sys, tempfile
import numpy as np, highspy
from concurrent.futures import ThreadPoolExecutor
N = int(sys.argv[1]); seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
ARMS = (sys.argv[3] if len(sys.argv) > 3 else 'pxy,oxy,px,ox').split(','); TH = sys.argv[4] if len(sys.argv) > 4 else '1'
A = os.path.dirname(os.path.abspath(__file__)); a0 = sys.argv; sys.argv = ['x', '0', '0']
s = open(A + '/fuzz_pull.py').read(); exec(s[:s.index('TR = dict')])
N, seed = int(a0[1]), int(a0[2]) if len(a0) > 2 else 0
E = {'ENOMOTO_MIP_FOLD': '0', 'ENOMOTO_MIP_LOG': '1', 'ENOMOTO_MIP_THREADS': TH}


def go(f, nodes, env):
    r = one(f, 60, nodes, {**E, **env}); t = r.stdout + r.stderr
    if 'panicked' in t: return dict(status='crash', err=t[t.index('panicked'):][:300]), 0, 0
    j = [l for l in t.splitlines() if l.startswith('{"sense"')]
    return (json.loads(j[-1]) if j else dict(status='crash', err=r.stderr[-300:])), sum(int(x) for x in re.findall(r'SUMCUT: (\d+) rows added', t)), len(re.findall('SUMCUT: the LP with the rows ended', t))


ran = bad = tried = rows = fail = up = 0; kinds = {}
while ran < N:
    g = random.Random(seed * 7919 + 13); t = g.random(); tried += 1; lp = blocks(g) if t < 0.9 else binpack(g) if t < 0.95 else color(g); seed += 1
    with tempfile.TemporaryDirectory() as d:
        f = d + '/a.mps'; write(lp, f); h = mip(f); r0 = go(f, 1, {})[0]
        for a in ARMS:
            e = {'ENOMOTO_MIP_SUMCUT': a}; r1, k1, x1 = go(f, 1, e)
            fail += x1
            if r1['status'] == 'crash': bad += 1; print('BAD 落ちた 種', seed - 1, a, r1, flush=True); continue
            if not k1: continue
            r, k, _ = go(f, 0, e); ran += 1; rows += k1; kinds[a] = kinds.get(a, 0) + 1
            z = h[1]; tol = 1e-6 * (1 + abs(z)); b1, b0 = r1.get('best_bound'), r0.get('best_bound')
            up += b1 is not None and b0 is not None and b1 > b0 + tol
            ok = h[0] == 'Optimal' and r['status'] == 'optimal' and abs(r['objective'] - z) <= tol and (b1 is None or b1 <= z + tol) or h[0] == 'Infeasible' and r['status'] == 'infeasible'
            if not ok: bad += 1; print('BAD 種', seed - 1, a, h, 'root', r1, 'full', r, flush=True)
print(f'行を戻した走り {ran} {kinds} (試し {tried}、種の終わり {seed}、{TH}T)、食い違い {bad}、足した後の LP が最適でない {fail}、戻した行 {rows}、根の下界が札なしより上 {up}')

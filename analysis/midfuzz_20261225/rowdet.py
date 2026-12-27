"""返した点が許容の幅を越える種の、破れの大きい行の中身 (SWEEP-BRANCH の問い合わせ、2026-12-27): python3 rowdet.py 種類 スレッド数 種... 
種ごとに wone2.py を別のプロセスで解き、比 (破れ ÷ (1e-6 + 8ε Σ|a x|)、有理数) が 1 を越える行を比の大きい順に出す
(行の下限・上限・活動・破れ・比と、行の各項の係数・列の値・整数か・列の境界・列の値の整数からのずれ)"""
import json, os, subprocess, sys
from fractions import Fraction as F
kind, th = sys.argv[1], sys.argv[2]
# 環境変数 BATCH=1 なら、fuzz (wfz.py、開始の種 9100000・1 プロセス 20 問) と同じ組の 20 種を 1 つのプロセスで続けて解き、その種の結果を見る
BATCH = os.environ.get('BATCH') == '1'; S0 = 9100000
D = os.path.dirname(os.path.abspath(__file__))
Q = '/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'
g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0], Q, 'exec'), g)
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
env = {**base, 'ENOMOTO_MIP_THREADS': th, 'OPENBLAS_NUM_THREADS': '1', 'ENOMOTO_MIP_REL_GAP': '1e-9'}
inf = float('inf')
for s in map(int, sys.argv[3:]):
    grp = [S0 + (s - S0) // 20 * 20 + k for k in range(20)] if BATCH else [s]
    r = subprocess.run([sys.executable, os.path.join(D, 'wone2.py'), kind, *map(str, grp)], env=env, capture_output=True, text=True, cwd='/', timeout=300 * len(grp))
    q = next(json.loads(l) for l in r.stdout.splitlines() if l.startswith('{') and json.loads(l)['seed'] == s)
    if q['x'] is None:
        print(json.dumps({'seed': s, 'th': int(th), 'batch': BATCH, 'status': q['status'], 'obj': q['obj'], 'x': None}), flush=True); continue
    (lo, up, cost, it, rows, rlo, rup), x0 = g['gen'](s, True); x = q['x']
    out = []
    for i, (t, a, b) in enumerate(zip(rows, rlo, rup)):
        act = sum(F(v) * F(x[j]) for j, v in t); W = F(1, 10**6) + 8 * F(2) ** -52 * sum(abs(F(v) * F(x[j])) for j, v in t)
        d = max(F(a) - act if a > -inf else F(0), act - F(b) if b < inf else F(0))
        if d / W > 1:
            terms = [{'j': j, 'a': v, 'x': x[j], 'int': bool(it[j]), 'lo': lo[j], 'up': up[j], **({'frac': abs(x[j] - round(x[j]))} if it[j] else {})} for j, v in t]
            out.append({'row': i, 'lo': a, 'up': b, 'act': float(act), 'viol': float(d), 'ratio': float(d / W), 'n_int': sum(1 for e in terms if e['int']), 'terms': terms})
    out.sort(key=lambda e: -e['ratio'])
    maxfrac = max([abs(x[j] - round(x[j])) for j in range(len(x)) if it[j]] or [0])
    print(json.dumps({'seed': s, 'th': int(th), 'batch': BATCH, 'status': q['status'], 'obj': q['obj'], 'max_int_frac': maxfrac, 'bad_rows': out}), flush=True)

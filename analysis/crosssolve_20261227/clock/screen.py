"""時計に左右される問題のふるい: screen.py python p58|wide 項目(カンマ区切り か 始め-終わり) [乱数の種の数 2] [並列 4]
決まった時計の走りと、全部の箇所に乱数の遅れを足した走りの 状態・値・下界・ノード・反復 を比べる。"""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)); py, kind, it = sys.argv[1:4]
ns = int(sys.argv[4]) if len(sys.argv) > 4 else 2; par = int(sys.argv[5]) if len(sys.argv) > 5 else 4
items = [str(v) for v in range(*map(int, it.split('-')))] if kind == 'wide' and '-' in it else it.split(',')
tmp = tempfile.mkdtemp(); subprocess.run(['gcc', '-O2', '-shared', '-fPIC', '-o', f'{tmp}/v.so', f'{here}/vclock.c', '-ldl'], check=True)
def run(a):
    e = dict(os.environ, LD_PRELOAD=f'{tmp}/v.so', VC_SEED=str(a[1]), PYTHONPATH=py, OPENBLAS_NUM_THREADS='1')
    try: r = subprocess.run([sys.executable, f'{here}/../order.py', '--w', kind, '1', a[0]], env=e, capture_output=True, text=True, timeout=200).stdout
    except subprocess.TimeoutExpired: return None
    r = [l[2:] for l in r.splitlines() if l.startswith('@@')]; return r[0] if r else '異常'
J = [(i, s) for i in items for s in range(ns + 1)]
with ThreadPoolExecutor(par) as ex: R = dict(zip(J, ex.map(run, J)))
bad = 0
for i in items:
    v = [R[i, s] for s in range(ns + 1)]
    if None in v: print(i, '時間切れ', sum(x is None for x in v)); continue
    if len(set(v)) > 1: bad += 1; print('違い', i, *v, sep='\n   ')
print(kind, len(items), '問: 時計で違う数', bad)

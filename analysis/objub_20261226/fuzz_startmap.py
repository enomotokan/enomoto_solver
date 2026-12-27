"""試作 ENOMOTO_MIP_STARTMAP の fuzz: scripts/mip_fuzz_*.py の一式を、再スタートを早める設定 (fuzz_symrestart.sh と同じ) と STARTMAP=1 で回し、
解を残した回数 (kept)・本当に外れて捨てた回数 (still) を数える。python3 fuzz_startmap.py 1|4 件数 作業木 [STARTMAP の値 (既定 1)]。1T は 4 本並列、4T は 1 本ずつ"""
import sys, os, glob, subprocess, time
from concurrent.futures import ThreadPoolExecutor
th, N, wt = sys.argv[1:4]; V = sys.argv[4] if len(sys.argv) > 4 else '1'
R = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + '/../../scripts') + '/'
E = dict(ENOMOTO_MIP_TREE_RESTART='force', ENOMOTO_T_MIP_RESTART_FIRST_FAC='0', ENOMOTO_T_MIP_RESTART_FAC='0', ENOMOTO_T_MIP_TREE_RESTART_FIRST='20', ENOMOTO_T_MIP_TREE_RESTART_EVERY='10', ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC='0',
         ENOMOTO_MIP_STARTMAP=V, ENOMOTO_MIP_LOG='1', OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS=th, FUZZ_THREADS=th, PYTHONPATH=wt + '/python')
def run(f):
    e = {**{k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}, **E}; t = time.time()
    try: r = subprocess.run([sys.executable, f, N], env=e, capture_output=True, text=True, timeout=1500, cwd='/'); o, er, c = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as x: o, er, c = (x.stdout or b'').decode(errors='replace'), (x.stderr or b'').decode(errors='replace'), '時間切れ'
    k = [er.count('MIP: restart '), er.count('at zero is feasible; kept'), er.count('at zero is still not feasible'), er.count('panicked')]
    ls = [l for l in o.strip().splitlines() if l.strip()]
    return k, f'{os.path.basename(f)} rc={c} {time.time()-t:.0f}s 再スタートの行 {k[0]} kept {k[1]} still {k[2]} panic {k[3]} | ' + ' / '.join(l[:200] for l in ls[-2:])
T = [0] * 4
with ThreadPoolExecutor(4 if th == '1' else 1) as ex:
    for k, l in ex.map(run, sorted(glob.glob(R + 'mip_fuzz_*.py'))): T = [a + b for a, b in zip(T, k)]; print(l, flush=True)
print(f'計 ({th}T、{N} 問ずつ): 再スタートの行 {T[0]}、kept {T[1]}、still {T[2]}、panic {T[3]}')

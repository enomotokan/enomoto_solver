"""fuzz 一式を 1T と 4T で: 1T は 4 本並列、4T は 1 本ずつ。fuzz_all.py 1|4 件数(MIP) pkg (pairrow の写し、試作 ENUMCONF・PRBSHRINK を入れて回す)"""
import sys,os,glob,subprocess,time
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/096189777443/scratchpad'; R='/home/user/enomoto_solver/scripts/'
th,N,pk=sys.argv[1:4]
J=[('lp_fuzz_vs_highs.py',a) for a in (['3000','simplex'],['2000','auto'],['1500','ipm_crossover'])] if False else []
J+=[(os.path.basename(f),[N]) for f in sorted(glob.glob(R+'mip_fuzz_*.py'))]
def run(j):
    f,a=j; e={**{k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')},'PYTHONPATH':f'{S}/{pk}','OPENBLAS_NUM_THREADS':'1','ENOMOTO_MIP_THREADS':th,'FUZZ_THREADS':th,**({'ENOMOTO_T_MIP_FEASABS':'1'} if os.environ.get('FA') else {}),'ENOMOTO_MIP_REL_GAP':'1e-9','ENOMOTO_MIP_ENUMCONF':'1','ENOMOTO_MIP_PRBSHRINK':'1'}
    t=time.time()
    try: r=subprocess.run([sys.executable,R+f,*a],env=e,capture_output=True,text=True,timeout=550,cwd='/'); o=r.stdout.strip().splitlines(); c=r.returncode
    except subprocess.TimeoutExpired as x: o=[(x.stdout or b'').decode()[-200:]]; c='時間切れ'
    open(f'{S}/fze_{th}_{f}_{a[-1]}.txt','w').write('\n'.join(o))
    return f'{f} {a} rc={c} {time.time()-t:.0f}s | '+' / '.join(l[:170] for l in o[-2:])
with ThreadPoolExecutor(4 if th=='1' else 1) as ex:
    for l in ex.map(run,J): print(l,flush=True)

import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/862524094415/scratchpad'; R='/home/user/enomoto_solver'
A={'VBMATの選び':{},'+差1e-6':{'ENOMOTO_DBGFT':'1'},'+並びを戻す':{'ENOMOTO_DBGRESET':'1'},'両方':{'ENOMOTO_DBGFT':'1','ENOMOTO_DBGRESET':'1'}}
for v in A.values(): v['ENOMOTO_MIP_VBCUT']='mr'; v['ENOMOTO_DBGP']='2'
def f(j):
    p,a,s=j; e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(PYTHONPATH=S+'/py10',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_NODE_LIMIT='1',ENOMOTO_T_MIP_SEED=str(s),**A[a])
    q=subprocess.run([sys.executable,R+'/analysis/rel240g_20261228/worker.py','ours',f'{R}/.miplib_cache/{p}.mps','200','1','1e-4'],cwd='/',env=e,capture_output=True,text=True)
    open(f'{S}/fz/e{p}_{list(A).index(a)}_{s}.err','w').write(q.stderr)
    r=json.loads(q.stdout.splitlines()[-1]); t=re.findall(r'TICKS cpu \S+ total (\d+)',q.stderr); return round(r['bound'],1),round(int(t[-1])/1e9,1)
J=[(p,a,s) for p in sys.argv[1:] for a in A for s in range(1,6)]
with ThreadPoolExecutor(2) as ex: X=dict(zip(J,ex.map(f,J)))
for p in sys.argv[1:]:
    for a in A: print(p,a,[X[p,a,s] for s in range(1,6)])

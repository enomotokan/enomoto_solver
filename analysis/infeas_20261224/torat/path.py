import json,subprocess,sys,os,re
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/879952414304/scratchpad/'; W='/home/user/es_fix'; sys.path.insert(0,W+'/scripts')
import run_miplib_benchmark as rb
from pathlib import Path
A='/home/user/enomoto_solver/analysis/infeas_20261224/'
P=sorted({j[0] for f in ('jobs_p58_t1_s1.json','jobs_inf_t1.json') for j in json.load(open(A+f)) if not j[0].endswith('.mps')})
B={'ENOMOTO_MIP_CUTINF':'0','ENOMOTO_MIP_INFCHK_NOHEUR':'0','ENOMOTO_T_MIP_PATH_STARTS':'1000'}
def run(a):
    p,v=a; e={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=S+v+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1'); 
    if v=='vL': e.update(B)
    m=rb.fetch(p,Path('/home/user/enomoto_solver/.miplib_cache'))
    try: r=subprocess.run([sys.executable,W+'/scripts/run_miplib_benchmark.py','--worker-ours',str(m),'--time-limit','30','--threads','1'],env=e,capture_output=True,text=True,errors='replace',timeout=200,cwd='/')
    except subprocess.TimeoutExpired: return a,None,[]
    d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{})
    h=[re.sub(r'\([\d.]+s\)','',l) for l in r.stderr.splitlines() if l.startswith('HNFPRE')]
    return a,(d.get('status'),d.get('nodes'),d.get('objective')),h
R={}
with ThreadPoolExecutor(4) as ex:
    for a,d,h in ex.map(run,[(p,v) for p in P for v in ('vL','vM')]): R[a]=(d,h)
hd=[];nd=[]
for p in P:
    a,b=R[p,'vL'],R[p,'vM']
    if a[1][:1]!=b[1][:1]: hd.append((p,a[1][:1],b[1][:1]))
    if a[0]!=b[0] and not (a[0] and b[0] and 'time_limit' in (a[0][0],b[0][0])): nd.append((p,a[0],b[0]))
print(len(P),'問。HNFPRE の最初の行が違う',len(hd)); [print(' ',*x,sep='\n   ') for x in hd]; print('終わった問題で答え・ノード数が違う',nd)
print('分数で使えなかった行があった問題',[p for p in P if any(re.search(r'rat_skip [1-9]',l) for l in R[p,'vM'][1])])

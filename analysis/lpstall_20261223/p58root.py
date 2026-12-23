import json,sys,subprocess,os,re,urllib.request
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/082379781701/scratchpad'; D=S+'/mip58'
P=json.load(open('/home/user/enomoto_solver/analysis/lcggain_20261208/p58.json'))
def get(n):
    f=f'{D}/{n}.mps.gz'
    if not os.path.exists(f):
        r=subprocess.run(['curl','-sSf','--retry','3','-o',f+'.t',f'https://miplib.zib.de/WebData/instances/{n}.mps.gz'],capture_output=True,text=True)
        if r.returncode: return n,r.stderr[:200]
        os.rename(f+'.t',f)
    return n,None
with ThreadPoolExecutor(4) as ex:
    bad=[x for x in ex.map(get,P) if x[1]]
print('取得できない',bad)
def one(a):
    n,v=a
    e=dict(os.environ,PYTHONPATH='/home/user/es_x/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_NODE_LIMIT='1',ENOMOTO_T_PRICE_DROP=v)
    p=subprocess.run(['python3','/home/user/es_x/scripts/run_miplib_benchmark.py','--worker-ours',f'{D}/{n}.mps.gz','--time-limit','15','--threads','1'],env=e,capture_output=True,text=True)
    t=p.stdout+p.stderr
    m=re.search(r'root LP (-?[\d.e+-]+) \((\d+) iters, ([\d.]+)s\)',t); k=re.search(r'dual simplex iterations (\d+) \(polish calls (\d+), polish iterations (\d+)',t)
    return n,v,m and m.groups(),k and tuple(map(int,k.groups()))
R={}
with ThreadPoolExecutor(3) as ex:
    for n,v,m,k in ex.map(one,[(n,v) for n in P for v in ('0','1')]): R[n,v]=(m,k)
json.dump([[*k,*v] for k,v in R.items()],open(S+'/lp/p58root.json','w'))
for n in P: 
    a,b=R[n,'0'],R[n,'1']; same='同じ' if a[0] and b[0] and a[0][:2]==b[0][:2] else '違う'
    print(f'{n:26} 根のLP {same} {a[0]} {b[0]} | 全体 {a[1]} {b[1]}')

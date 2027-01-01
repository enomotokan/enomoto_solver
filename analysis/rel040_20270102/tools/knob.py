import subprocess,sys,os,re,json
from concurrent.futures import ThreadPoolExecutor
v,s,t=sys.argv[1:4]; W='/home/user/enomoto_solver/analysis/midfuzz_20261225/wone.py'
K=sorted(set(re.findall(r'"(ENOMOTO_[A-Z0-9_]+)"',subprocess.run(['grep','-rhoE','"ENOMOTO_[A-Z0-9_]+"',f'/home/user/rel040/{v}/src'],capture_output=True,text=True).stdout)))
base={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}; base.update(PYTHONPATH=f'/home/user/rel040/{v}/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=t)
def go(k):
    try: r=subprocess.run([sys.executable,W,s],env={**base,**({k:'0'} if k else {})},capture_output=True,text=True,cwd='/',timeout=20); q=json.loads([l for l in r.stdout.splitlines() if l.startswith('{')][-1]); return k,q['status'],q['obj']
    except Exception as e: return k,'err',type(e).__name__
b=go(None); print(len(K),b,flush=True)
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(go,K):
        if r[1:]!=b[1:] : print(r,flush=True)

"""屑の割合の数え: python tinycnt.py <ログの置き場>"""
import json,os,subprocess,sys
from pathlib import Path
W=Path('/home/user/enomoto_solver');sys.path.insert(0,str(W/'scripts'))
from run_miplib_benchmark import fetch
from concurrent.futures import ThreadPoolExecutor
P=['10teams','mzzv42z','physiciansched6-2','neos-2075418-temuka','bab6','sing326','waihi'] 
import glob
def f(n):
    c=[x for x in glob.glob(str(W/'.miplib_cache/*')) if n in x]
    n2=os.path.basename(c[0]).split('.mps')[0] if c else n
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_DEBUG_LU_TINYCNT='1')
    p=subprocess.run([sys.executable,str(W/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(fetch(n2,W/'.miplib_cache')),'--time-limit','250','--threads','1'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=e)
    open(f'{sys.argv[1]}/{n}.log','wb').write(p.stdout);print(n,n2,flush=True)
list(ThreadPoolExecutor(4).map(f,P))

"""既定で入っている札を 1 つずつ切って、誤答の種が正しい値に戻る札を探す: sweep.py 種=正しい値 ..."""
import re,glob,subprocess,sys,os,json
from concurrent.futures import ThreadPoolExecutor
N={}
for f in glob.glob('src/**/*.rs',recursive=True):
    t=open(f).read()
    for n,d in re.findall(r'env_def!\(\s*"(ENOMOTO_[A-Z0-9_]+)"\s*,\s*"([^"]*)"',t):
        if d not in('','0'): N[n]='0'
    for n,d in re.findall(r'tunable!\(\s*"(ENOMOTO_T_[A-Z0-9_]+)"\s*,\s*(\d+)(?:usize|u32|i32|u8)',t):
        if d!='0': N.setdefault(n,'0')
    for n in re.findall(r'"(ENOMOTO_MIP_NO_[A-Z0-9_]+)"',t): N.setdefault(n,'1')
base={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; base.update(ENOMOTO_MIP_REL_GAP='1e-9',ENOMOTO_MIP_THREADS='1')
T={int(a.split('=')[0]):float(a.split('=')[1]) for a in sys.argv[1:]}
def one(n):
    try: r=subprocess.run([sys.executable,'/home/user/enomoto_solver/analysis/midfuzz_20261225/wone2.py','small',*map(str,T)],env={**base,**({n:N[n]} if n else {})},capture_output=True,text=True,cwd='/',timeout=100)
    except subprocess.TimeoutExpired: return n,{}
    return n,{q['seed']:(q['status'],q['obj']) for q in map(json.loads,[l for l in r.stdout.splitlines() if l.startswith('{')])}
print('札',len(N),'何も変えない',one(None)[1],flush=True)
with ThreadPoolExecutor(3) as ex:
    for n,o in ex.map(one,sorted(N)):
        h=[(s,v) for s,v in o.items() if v[1] is not None and abs(v[1]-T[s])<=1e-3]
        if h: print(n,h,flush=True)
print('end')

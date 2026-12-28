"""VB01 の前までの秒と、変種ごとのサブ MIP の秒・手間: 1T、最初の VB01 の終わりで止める"""
import glob,json,os,re,signal,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/791432708103/scratchpad/'; seen={}
for d in [S+x for x in ('mb','coll','un','hit','hv','c240','pm')]+['/home/user/enomoto_solver/.miplib_cache']:
    for f in glob.glob(d+'/*.mps*'): seen.setdefault(os.path.basename(f).split('.mps')[0],f)
N='decomp2 drayage-100-23 drayage-25-23 gmu-35-40 gmu-35-50 hypothyroid-k1 k1mushroom splice1k1 roi5alpha10n8 neos-4532248-waihi supportcase40 neos-4647030-tutaki neos-2075418-temuka neos-4413714-turia ns1760995 nexp-150-20-8-5 roi2alpha3n4 neos-933966 reblock115'.split()
def one(n):
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=S+'pkgs',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_THREADS='1')
    p=subprocess.Popen([sys.executable,'/home/user/enomoto_solver/analysis/sumfold_20261225/bounds.py','--one',seen[n],'300','0'],env=e,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',cwd='/',start_new_session=True)
    t0=None; b=None; subs=[]
    for l in p.stdout:
        t=time.time()
        if l.startswith('MIP') and t0 is None: t0=t
        if 'MIP: early probing' in l and b is None: b=t-t0
        if m:=re.search(r'VB01 \(([^)]*)\): sub-MIP stopped.*?, (\w+), \d+ nodes, (\S+) ticks \(([\d.]+)s\)',l): subs.append((m[1],m[2],float(m[4])))
        if m:=re.search(r'VB01 \(([^)]*)\): sub-MIP solution (\S+)',l): subs[-1]+=(float(m[2]),)
        if m:=re.search(r'VB01 on the presolved problem: (\S+) \(([\d.]+)s',l): break
    os.killpg(p.pid,signal.SIGKILL); p.wait()
    return n,round(b or -1,2),m[2] if m else None,subs
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(one,N): print(*r,flush=True)

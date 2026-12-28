# 葉の LP 1 本が枠を越えた回数と秒 (ENOMOTO_MIP_DIAG_LEAFOVER)。P58 と hn の問題、300 秒。1T は 3 本並べる (数えだけ、秒は参考)、4T は直列
import subprocess,os,json,glob,re,sys
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'; out=S+'/w33/res.jsonl'
fs=[(n,sorted(glob.glob(f'{R}/.miplib_cache/{n}.mps*'))[0]) for n in open(S+'/p58.lst').read().split()]
fs+=[(os.path.basename(f)[:-4],f) for f in sorted(glob.glob(S+'/hn/*.mps'))]
done={(d['n'],d['T']) for d in map(json.loads,open(out))} if os.path.exists(out) else set()
def one(a):
    n,f,T=a
    if (n,T) in done or os.path.exists(S+'/w33/stop'): return
    e={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=S+'/pkgA',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=str(T),ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_DIAG_LEAFOVER='1',ENOMOTO_MIP_DIAG_LCGB='1')
    L=f'{S}/w33/l/{n}.{T}.log'
    with open(L,'w') as o: subprocess.run(['python3',R+'/analysis/sumfold_20261225/bounds.py','--one',f,'300','0'],env=e,stdout=o,stderr=o)
    t=open(L,errors='replace').read(); m=re.findall(r'^\{"sense.*$',t,re.M)
    ov=re.findall(r'LEAFOVER (\w+) work (\S+) budget (\S+) secs (\S+) (\w+)',t)
    lt=re.findall(r'LCGTHREAD: (\{.*?\})\n',t)
    d=dict(n=n,T=T,r=json.loads(m[-1]) if m else None,over=len(ov),osec=round(sum(float(x[3]) for x in ov),2),omax=max([float(x[3]) for x in ov],default=0),ratio=max([float(x[1])/float(x[2]) for x in ov],default=0),leaf=[re.findall(r'"(?:lcg_secs|leaf_lps|leaf_lp_secs|rounds)": ([\d.]+)',x) for x in lt])
    open(out,'a').write(json.dumps(d)+'\n')
with ThreadPoolExecutor(3) as ex: list(ex.map(one,[(n,f,1) for n,f in fs]))
for n,f in fs: one((n,f,4))

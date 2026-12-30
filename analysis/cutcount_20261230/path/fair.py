import sys,json
from pathlib import Path
from multiprocessing import Pool
sys.path.insert(0,'/home/user/enomoto_solver/analysis/cutcount_20261230/path')
_a=sys.argv; sys.argv=['x']; import numpy as np, highspy, table as T; sys.argv=_a
from analyze import *
def f(a):
    d,st=a; f=Path(d)/st; rd=read_lp(f.with_suffix('.lp')); S={}
    big=f.with_suffix('.ours').stat().st_size>5e8
    for e in ('.highs','.ours'):
        for l in open(f.with_suffix(e)):
            if l[0]!='K': continue
            q=l.split(None,3)
            if q[1] not in ('0','1','99','100','110','112','116','122'): continue
            if big and q[2]!='0' and q[1] not in('1','100','110'): continue
            k=parse_cut(l.split()); S.setdefault(k[0],{}).setdefault(k[1],[]).append((k[5],k[6],k[7]))
    h=model(rd); h.run(); z0=h.getInfo().objective_function_value; bs=h.getBasis()
    al=lambda a:[c for s in S.get(a,{}).values() for c in s]
    base=S.get(99,{}).get(0,[])+al(100)+al(110); o={}
    for nm,ks in dict(base=base,H0=base+S.get(1,{}).get(0,[]),H=base+al(1),H0nov=base+S.get(0,{}).get(0,[]),a112=base+al(112),a116=base+al(116),a122=base+al(122)).items():
        h.setBasis(bs); b=bound(h,ks,600); o[nm]=None if b is None or b[0] is None else b[0]-z0
    return Path(d).name.rsplit('_',1),st,z0,o
if __name__=='__main__':
    R=[json.loads(l) for q in sys.argv[2:] for l in open(q)]
    n={}
    for r in R: n[r['p'],r['pt']]=len({q['stem'] for q in R if (q['p'],q['pt'])==(r['p'],r['pt'])})
    RR={(r['p'],r['pt'],r['stem']):r for r in R}
    J=[]
    for w in open(sys.argv[1]):
        d,st=w.split(); J.append((d,st))
    with Pool(2,maxtasksperchild=1) as P:
        for (p,pt),st,z0,o in P.imap_unordered(f,J):
            r=RR[p,pt,st]; t=T.one({**r,'A':{'u.0':{'gain':1.0}}},n[p,pt]>1); u=t['u'][0] if t else None
            # u = min(1, 1/d) なので d を直に取り直す
            D=None
            if t:
                for sc in (1e-9,): D=sc/T.one({**r,'A':{'u.0':{'gain':sc}}},n[p,pt]>1)['u'][0]
            print(p,pt,st,'d %s'%D,' '.join(f"{k} {'-' if v is None else '%.4f'%(min(1,v/D) if D else v)}" for k,v in o.items()),flush=True)

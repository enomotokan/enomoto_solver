"""smallcoef の種の最適を有理数だけで出す。整数の組を固定し、連続の部分は頂点の総当たり。使い方: PYTHONPATH=<版> python3 smallcoef_exact.py [--all] 種…
既定は当方・HiGHS・作った点の整数の組だけを、行の緩め (0・相対 1e-16・絶対 1e-9・絶対 1e-6) ごとに解く。--all は整数の組を全部試す (緩め 0 と相対 1e-16、各 100 秒まで)。
2026-12-25 に直した: 前の形は F(eps)*(1+max(…)) で有理数と浮動小数を掛けていて、右辺から倍精度に落ちていた (README の 25 節)"""
import sys,random,itertools
from fractions import Fraction as F
import highspy
P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; src=open(P).read(); src=src[src.index('def gen('):src.index('def ours(')]
inf=float('inf'); exec(src)
def solve(A,b):
    n=len(b); M=[list(r)+[v] for r,v in zip(A,b)]
    for i in range(n):
        k=next((k for k in range(i,n) if M[k][i]!=0),None)
        if k is None: return None
        M[i],M[k]=M[k],M[i]; pv=M[i][i]; M[i]=[v/pv for v in M[i]]
        for k in range(n):
            if k!=i and M[k][i]!=0:
                f=M[k][i]; M[k]=[a-f*c for a,c in zip(M[k],M[i])]
    return [M[i][n] for i in range(n)]
g={}; full=open(P).read(); exec(full[:full.index('if len(sys.argv) > 3')],g); ALL='--all' in sys.argv; seeds=[int(a) for a in sys.argv[1:] if a!='--all']
def exact(lp,xi,rel=0,ab=0):
    lo,up,c,it,rows,l,u=lp; C=[j for j in range(len(lo)) if not it[j]]; n=len(C); cons=[]
    for r,a,b in zip(rows,l,u):
        f=sum((F(v)*xi[j] for j,v in r if it[j]),F(0)); d=dict(r); row=[F(d.get(j,0)) for j in C]
        m=max([abs(F(q)) for q in (a,b) if abs(q)<inf]+[F(0)])+sum((abs(F(v)*xi[j]) for j,v in r if it[j]),F(0)); e=F(rel)*m+F(ab)
        if b<inf: cons.append((row,F(b)+e-f))
        if a>-inf: cons.append(([-v for v in row],-(F(a)-e-f)))
    for k,j in enumerate(C):
        z=[F(0)]*n; z[k]=F(1); cons.append((z,F(up[j]))); cons.append(([-v for v in z],-F(lo[j])))
    assert all(isinstance(q,F) and all(isinstance(v,F) for v in r) for r,q in cons)
    best=None
    for s in itertools.combinations(range(len(cons)),n):
        y=solve([cons[i][0] for i in s],[cons[i][1] for i in s])
        if y is None or any(sum((a*b for a,b in zip(r,y)),F(0))>q for r,q in cons): continue
        assert all(isinstance(v,F) for v in y)
        v=sum((F(c[j])*q for j,q in zip(C,y)),F(0))
        if best is None or v<best: best=v
    return None if best is None else float(best+sum((F(c[j])*xi[j] for j in range(len(lo)) if it[j]),F(0)))
L=[(0,0),(F(1,10**16),0),(0,F(1,10**9)),(0,F(1,10**6))]
def points():
  for k in seeds:
    lp,x0=gen(k,True); st,v,x=highs(lp,True); s2,v2,y=g['ours'](lp,None); pts={}
    for nm,z in (('当方',y),('HiGHS',x),('作った点',x0)):
        if z is not None: pts.setdefault(tuple(round(a) if t else 0 for a,t in zip(z,lp[3])),[]).append(nm)
    for z,nm in pts.items(): print(k,'/'.join(nm),'| 当方',v2,'HiGHS',v,'| 緩め 0, 相対1e-16, 絶対1e-9, 絶対1e-6:',[exact(lp,z,*e) for e in L],flush=True)
def every():
    import math,time
    for k in seeds:
        lp,x0=gen(k,True); lo,up,c,it,rows,l,u=lp; I=[j for j in range(len(lo)) if it[j]]
        size=math.prod(int(up[j]-lo[j])+1 for j in I); C=len(lo)-len(I); s2,v2,y=g['ours'](lp,None); t=time.time()
        out=[]
        for rel in (0,F(1,10**16)):
            best=None; cnt=0
            if size<=3e6:
                R=[]
                for r,a,b in zip(rows,l,u):
                    m0=max([abs(F(q)) for q in (a,b) if abs(q)<inf]+[F(0)])
                    lc=sum((min(F(v)*F(lo[j]),F(v)*F(up[j])) for j,v in r if not it[j]),F(0)); uc=sum((max(F(v)*F(lo[j]),F(v)*F(up[j])) for j,v in r if not it[j]),F(0))
                    R.append(([(I.index(j),F(v)) for j,v in r if it[j]],a,b,lc,uc,m0))
                for z in itertools.product(*[range(int(lo[j]),int(up[j])+1) for j in I]):
                    if time.time()-t>100: best='時間切れ'; break
                    ok=True
                    for r,a,b,lc,uc,m0 in R:
                        s=sum((v*z[i] for i,v in r),F(0)); e=F(rel)*(m0+sum((abs(v*z[i]) for i,v in r),F(0)))
                        if (b<inf and s+lc>F(b)+e) or (a>-inf and s+uc<F(a)-e): ok=False; break
                    if not ok: continue
                    xi=[0]*len(lo)
                    for j,q in zip(I,z): xi[j]=q
                    w=exact(lp,xi,rel); cnt+=1
                    if w is not None and (best is None or w<best[0]): best=(w,z)
            out.append((best,cnt))
        print(k,'整数の組',size,'連続',C,'| 当方',s2,v2,'| 緩め 0:',out[0],'| 相対1e-16:',out[1],flush=True)
every() if ALL else points()

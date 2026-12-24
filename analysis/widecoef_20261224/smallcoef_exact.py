"""smallcoef の BAD の点の整数を固定し、行の右辺を 1e-13 相対だけ緩めた LP を有理数で解いて、本当に実行可能な最良の値を出す (列が少ないので頂点の総当たり)"""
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
def exact(lp,xi):
    lo,up,c,it,rows,l,u=lp; C=[j for j in range(len(lo)) if not it[j]]; n=len(C); cons=[]
    for r,a,b in zip(rows,l,u):
        f=sum((F(v)*xi[j] for j,v in r if it[j]),F(0)); d=dict(r); row=[F(d.get(j,0)) for j in C]; s=sum(abs(v)*max(abs(xi[j]),0) for j,v in r if it[j])
        e=F(1e-13)*(1+max(abs(a) if a>-inf else 0,abs(b) if b<inf else 0)+F(s))
        if b<inf: cons.append((row,F(b)+e-f))
        if a>-inf: cons.append(([-v for v in row],-(F(a)-e-f)))
    for k,j in enumerate(C):
        z=[F(0)]*n; z[k]=F(1); cons.append((z,F(up[j]))); cons.append(([-v for v in z],-F(lo[j])))
    best=None
    for s in itertools.combinations(range(len(cons)),n):
        y=solve([cons[i][0] for i in s],[cons[i][1] for i in s])
        if y is None or any(sum(a*b for a,b in zip(r,y))>q for r,q in cons): continue
        v=sum(F(c[j])*q for j,q in zip(C,y))
        if best is None or v<best: best=v
    return None if best is None else float(best+sum(F(c[j])*xi[j] for j in range(len(lo)) if it[j]))
for k in map(int,sys.argv[1:]):
    lp,x0=gen(k,True); st,v,x=highs(lp,True); xi=[round(a) for a in x]
    ob=sum(a*b for a,b in zip(lp[2],x0))
    print(k,'HiGHS',st,v,'同じ整数で厳密に',exact(lp,xi),'| 作った点',ob,'同じ整数で厳密に',exact(lp,[round(a) for a in x0]),flush=True)

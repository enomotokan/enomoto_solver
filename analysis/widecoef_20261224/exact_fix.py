"""広い係数の MIP の答えの整数を固定し、残りの連続列の LP を有理数の単体法 (Bland) で解く。厳密に実行可能なら最適値、不能なら破れの最大の最小。
使い方: PYTHONPATH=<版> python3 exact_fix.py 種 [点のファイル (1 行 1 値)]。点を省くと当方の答えを使う"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
from fractions import Fraction as F
import lp_fuzz_wide as W
def exact(p,xi):
    lo,up,isint,c,rows=p; n=len(lo)
    free=[j for j in range(n) if not isint[j]]; k=len(free); ix={j:i for i,j in enumerate(free)}
    A=[];b=[]  # A y <= b , y>=0 (x=lo+y)
    def add(r,s,rhs):
        row=[F(0)]*k; rr=F(rhs)*s
        for j,v in r:
            if isint[j]: rr-=s*F(v)*F(round(xi[j]))
            else: row[ix[j]]+=s*F(v); rr-=s*F(v)*F(lo[j])
        A.append(row);b.append(rr)
    inf=float('inf')
    for r,l,u in rows:
        if u<inf: add(r,1,u)
        if l>-inf: add(r,-1,l)
    for j in free:
        if up[j]<inf: add([(j,1.0)],1,up[j])
    m=len(A)
    # 双対単体でなく 2 段: 人工変数 t: A y - t <= b, min t
    T=[A[i]+[F(-1)]+[F(int(i==q)) for q in range(m)]+[b[i]] for i in range(m)]
    N=k+1+m; B=[k+1+i for i in range(m)]
    def piv(i,j,objs):
        pv=T[i][j]; T[i]=[v/pv for v in T[i]]
        for R in T+objs:
            if R is not T[i] and R[j]!=0:
                f=R[j]; Ti=T[i]
                for q in range(N+1):
                    if Ti[q]!=0: R[q]-=f*Ti[q]
        B[i]=j
    o1=[F(0)]*(N+1); o1[k]=F(1)
    o2=[F(c[j]) for j in free]+[F(0)]*(1+m+1)
    objs=[o1,o2]
    i=min(range(m),key=lambda i:T[i][N])
    if T[i][N]<0: piv(i,k,objs)
    def run(o,ban):
        while True:
            j=next((q for q in range(N) if q not in ban and o[q]<0),None)
            if j is None: return
            c_=[(T[i][N]/T[i][j],B[i],i) for i in range(m) if T[i][j]>0]
            if not c_: return 'unb'
            piv(min(c_)[2],j,objs)
    run(o1,())
    t=-o1[N]
    if t>0: return ('infeas, min max-violation',float(t))
    if k in B:
        i=B.index(k); j=next(q for q in range(N) if q!=k and T[i][q]!=0); piv(i,j,objs)
    run(o2,(k,))
    base=sum(F(c[j])*F(round(xi[j])) if isint[j] else F(c[j])*F(lo[j]) for j in range(n))
    return ('opt',float(base-o2[N]))
if __name__=='__main__':
    p=W.gen(int(sys.argv[1]),True)
    if len(sys.argv)>2: x=[float(v) for v in open(sys.argv[2])]
    else: st,o,x=W.ours(p); print(st,o)
    print(exact(p,x))

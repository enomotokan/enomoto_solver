"""smallcoef の種の仕分け: scx.py 種 [秒]。行を緩めない厳密な最適 (有理数の分枝限定 exbb) と、丸め 1 つ分 (相対 2^-52 × 行の大きさ)・絶対 1e-9・1e-6 緩めた最適を、当方の値・行の破れと並べる"""
import sys,os; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032']; sys.setrecursionlimit(99999)
from fractions import Fraction as F
P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; g={}; full=open(P).read(); exec(full[:full.index('if len(sys.argv) > 3')],g)
import exbb
inf=float('inf'); s=int(sys.argv[1]); T=float(sys.argv[2]) if len(sys.argv)>2 else 120
lp,x0=g['gen'](s,True); lo,up,c,it,rows,l,u=lp
def ev(x):
    if x is None: return 'なし'
    x=[F(round(v)) if i else F(v) for v,i in zip(x,it)]; b=(F(0),None,F(0))
    for i,r in enumerate(rows):
        a=sum((F(v)*x[j] for j,v in r),F(0)); m=sum((abs(F(v)*x[j]) for j,v in r),F(0))
        for d in ((F(l[i])-a) if abs(l[i])<inf else F(0),(a-F(u[i])) if abs(u[i])<inf else F(0)):
            if d>b[0]: b=(d,i,d/m if m else F(0))
    return '%.12g 破れ %.1e (行 %s、相対 %.0e)'%(float(sum(F(a)*q for a,q in zip(c,x))),float(b[0]),b[1],float(b[2]))
st,ob,x=g['ours'](lp,20); hs,hv,hx=g['highs'](lp,True)
out=[f'種 {s}: 当方 {st} {ev(x)} | HiGHS {hs} {ev(hx)} | 作った点 {ev(x0)}']
def mag(i):
    b=[abs(F(q)) for q in (l[i],u[i]) if abs(q)<inf]; return max(b+[F(1)])
L=(lo,up,c,it,rows,l,u); sd=[z for z in (x,hx,x0) if z is not None]
for nm,e in (('0',lambda i:F(0)),('丸め',lambda i:mag(i)/2**52),('1e-9',lambda i:F(1,10**9)),('1e-6',lambda i:F(1,10**6))):
    try: r=exbb.solve(L,e,T,sd); out.append(f'   緩め {nm}: {r[0]} '+('なし' if r[1] is None else '%.12g'%float(r[1]))+('' if r[2] is None else ' 整数 '+str([int(v) for v,i in zip(r[2],it) if i])))
    except Exception as ex: out.append(f'   緩め {nm}: 例外 {ex!r}')
print('\n'.join(out),flush=True)

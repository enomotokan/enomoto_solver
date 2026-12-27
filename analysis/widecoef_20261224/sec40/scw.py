"""広い係数の種の仕分け: scw.py 種 [秒]。1T・4T の当方の点と HiGHS の点の、元の行の破れ (有理数) と、行を緩めない / 丸め 1 つ分 / 1e-9 / 1e-6 緩めた厳密な最適 (有理数の分枝限定 exbb)"""
import sys,os; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032']; sys.setrecursionlimit(99999)
from fractions import Fraction as F
import exbb
Q='/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read(),Q,'exec'),g)
inf=float('inf'); s=int(sys.argv[1]); T=float(sys.argv[2]) if len(sys.argv)>2 else 60
p=g['gen'](s,True); lo,up,it,c,R=p; rows=[r for r,a,b in R]; l=[a for r,a,b in R]; u=[b for r,a,b in R]
def fx(x): return [F(round(v)) if i else F(v) for v,i in zip(x,it)]
def ev(x):
    if x is None: return 'なし'
    x=fx(x); b=(F(0),None,F(0)); q=max(float(max(F(a)-v,v-F(d) if d<inf else F(0))) for a,v,d in zip(lo,x,up))
    for i,r in enumerate(rows):
        a=sum((F(v)*x[j] for j,v in r),F(0)); m=sum((abs(F(v)*x[j]) for j,v in r),F(0))
        for d in ((F(l[i])-a) if abs(l[i])<inf else F(0),(a-F(u[i])) if abs(u[i])<inf else F(0)):
            if d>b[0]: b=(d,i,d/m if m else F(0))
    return '%.12g 行の破れ %.1e (行 %s、相対 %.0e) 列 %.0e 整数 %s'%(float(sum(F(a)*v for a,v in zip(c,x))),float(b[0]),b[1],float(b[2]),max(q,0),[int(v) for v,i in zip(x,it) if i])
sd=[]
for t in ('1','4'):
    os.environ['ENOMOTO_MIP_THREADS']=t; r=g['ours'](p); print(f'種 {s} 当方 {t}T {r[0]} {ev(r[2])}',flush=True); sd+=[r[2]] if r[2] is not None else []
mag=lambda i: max([abs(F(q)) for q in (l[i],u[i]) if abs(q)<inf]+[F(1)])
for nm,e in (('0',lambda i:F(0)),('丸め',lambda i:mag(i)/2**52),('1e-9',lambda i:F(1,10**9)),('1e-9相対',lambda i:mag(i)/10**9),('1e-6',lambda i:F(1,10**6))):
    try: r=exbb.solve((lo,up,c,it,rows,l,u),e,T,sd); print(f'   緩め {nm}: {r[0]} '+('なし' if r[1] is None else '%.12g'%float(r[1]))+('' if r[2] is None else ' 整数 '+str([int(v) for v,i in zip(r[2],it) if i])),flush=True)
    except Exception as ex: print(f'   緩め {nm}: 例外 {ex!r}')

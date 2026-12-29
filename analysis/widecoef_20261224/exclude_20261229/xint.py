import sys
R='/home/user/enomoto_solver/'; sys.path[:0]=[R+'analysis/widecoef_20261224/exact032']; import exbb
from fractions import Fraction as F
for a in sys.argv[1:]:
    kind,s=a.split(':'); s=int(s); Q=R+{'wide':'scripts/lp_fuzz_wide.py','small':'analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
    sys.argv=[Q,'1',str(s)]; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0],Q,'exec'),g)
    if kind=='small': L,_=g['gen'](s,True)
    else:
        lo,up,it,c,R_=g['gen'](s,True); L=(lo,up,c,it,[r[0] for r in R_],[r[1] for r in R_],[r[2] for r in R_])
    lo,up,c,it,rows,l,u=L
    for e in (0,1e-9,1e-6):
        q=exbb.solve(L,lambda i:F(e)*(1 if e<1e-7 else 1),tl=20); print(kind,s,'緩め',e,q[0],None if q[1] is None else float(q[1]),flush=True)
    print('  整数',[(lo[j],up[j]) for j in range(len(lo)) if it[j]])

"""種の問題・作った点 x0・(PYTHONPATH の) HiGHS の解を出す: python show.py 種"""
import sys; s=int(sys.argv[1]); sys.argv=['x','0']
import fuzz_smallcoef as F
lp,x0=F.gen(s,True); lo,up,c,it,rows,rlo,rup=lp
for j in range(len(lo)): print(f"x{j} {'int' if it[j] else 'cont'} [{lo[j]:g},{up[j]:g}] c={c[j]:g} x0={x0[j]:g}")
for r,l,u in zip(rows,rlo,rup): print(f"{l!r} <= " + " ".join(f"{a:+.6g}*x{j}" for j,a in r) + f" <= {u!r}")

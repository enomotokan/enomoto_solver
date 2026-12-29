import sys,itertools
from enomoto_solver import Model
L=[l.split() for l in open(sys.argv[1])]; n,m=map(int,L[0]); f=float
C=L[1:1+n]; R=L[1+n:1+n+m]
M=Model(); x=[M.add_variable(int if 'i' in c else float,f(c[0]),f(c[1])) for c in C]
M.set_objective(sum(f(c[2])*v for c,v in zip(C,x)))
for r in R:
    lo,up=f(r[0]),f(r[1]); e=sum(f(r[4+2*k])*x[int(r[3+2*k])] for k in range(int(r[2])))
    if lo==up: M.add_constraint(e==lo)
    else:
        if lo>-1e300: M.add_constraint(e>=lo)
        if up<1e300: M.add_constraint(e<=up)
s=M.solve(threads=int(sys.argv[2]), mip_rel_gap=float(sys.argv[3])); print('R',s.status,s.objective,[v.value for v in x])

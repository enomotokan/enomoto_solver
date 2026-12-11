"""種 306 の研磨の LP (整数を固定した LP) を単独で解く"""
import sys; sys.argv=['x','0']
import fuzz_smallcoef as F
from enomoto_solver import Model
lo,up,c,it,rows,rlo,rup=F.gen(306)
fix={0:0,1:1,2:2,3:0,4:4,5:0}
M=Model(); xs=[M.add_variable(float, fix.get(j,lo[j]), fix.get(j,up[j])) for j in range(len(lo))]
M.set_objective(sum(cc*x for cc,x in zip(c,xs)))
for r,l,u in zip(rows,rlo,rup):
    e=sum(v*xs[j] for j,v in r)
    if u<float('inf'): M.add_constraint(e<=u)
s=M.solve()
print(s.status, s.objective, [x.value for x in xs])

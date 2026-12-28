import sys,re
D='/tmp/claude-0/s/690987479085/scratchpad/'; sys.path.insert(0,D+'wtn/analysis/control30_20261228'); sys.argv=['x','1','--wide']
import fuzz_switch as f
from enomoto_solver import Model
q=f.gen(11518); B={}
for l in open(D+'wtn/analysis/widecoef_20261224/sec72/bounds_11518.txt'):
    a=l.split(); k=int(a[0]); B[k]=(-0.0 if k!=26 and float(a[1])==0 else float(a[1]),float(a[2]))
assert len(B)==26
n=[0]; a0=Model.add_variable
def av(self,ty,lo,up):
    i=n[0]; n[0]+=1
    if i in B: lo,up=B[i]
    return a0(self,ty,lo,up)
Model.add_variable=av; print('R (',f.ours(q))

import sys; from collections import Counter
sys.path.insert(0,"/home/user/es_mg/analysis/highsfix_20261211")
import fuzz_smallcoef as F
s=int(sys.argv[1]); p,_=F.gen(s,True); c=Counter()
import inspect
for k in range(int(sys.argv[2])):
    r=F.ours(p); st,o,x=r[0],r[1],r[2]
    c[st,None if o is None else float(f"{o:.7g}"),bool(x) and F.feasible(p,x)]+=1
print("S54",s,dict(c),flush=True)

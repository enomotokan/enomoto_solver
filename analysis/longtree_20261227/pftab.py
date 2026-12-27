import sys,collections
sys.argv=["t",sys.argv[1],sys.argv[2],"x"]
import importlib.util; sp=importlib.util.spec_from_file_location("t","/home/user/enomoto_solver/analysis/longtree_20261227/table.py"); t=importlib.util.module_from_spec(sp); sp.loader.exec_module(t)
P="timtab1 pk1 roll3000 mas76 eil33-2 mc11 binkar10_1 glass4 csched008 neos-4954672-berkel".split()
A=collections.defaultdict(dict)
for p in P:
    for v in("x1","q1"):
        s,T,n=t.pf(p,v)
        for k,x in s.items(): A[k][p,v]=100*x/T
r=sorted(A,key=lambda k:-sum(A[k].values()))[:50]
print("mean",*[p[:7] for p in P])
for k in r: print(f"{sum(A[k].values())/20:5.2f}",*["%4.1f/%-4.1f"%(A[k].get((p,'x1'),0),A[k].get((p,'q1'),0)) for p in P],k[-75:])

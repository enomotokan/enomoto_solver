import sys,json,importlib.util,glob
d,a,b=sys.argv[1:4]; ps=sys.argv[4].split(","); names=sys.argv[5].split(",") if len(sys.argv)>5 else []
sys.argv=["t",d,"x","x"]; sp=importlib.util.spec_from_file_location("t","/home/user/enomoto_solver/analysis/longtree_20261227/table.py"); t=importlib.util.module_from_spec(sp); sp.loader.exec_module(t)
for p in ps:
    A,B=[t.cg(f"{d}/cg.{v}.{p}.x1.cg") for v in(a,b)]; J,K=[json.load(open(f"{d}/cg.{v}.{p}.x1.json")) for v in(a,b)]
    same=all(J[k]==K[k] for k in("nodes","obj","bound","lp_iters","status")); ia,ib=[sum(x[0] for x in X.values()) for X in(A,B)]; l=[sum(x[1] for x in X.values()) for X in(A,B)]
    print(p,"道筋同じ" if same else "**違う**",J["lp_iters"],K["lp_iters"],f"命令 {ia/1e9:.2f}G→{ib/1e9:.2f}G {ib/ia:.4f} L1外れ {l[1]/l[0]:.4f}")
    r=sorted(set(A)|set(B),key=lambda k:-abs(A[k][0]-B[k][0]))[:8]
    for k in r: print("   %-60s %8.1fM→%8.1fM  L1 %6.2fM→%6.2fM"%(k[-60:],A[k][0]/1e6,B[k][0]/1e6,A[k][1]/1e6,B[k][1]/1e6))

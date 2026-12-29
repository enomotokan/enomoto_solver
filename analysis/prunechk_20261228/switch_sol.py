# 種の真の最適解を選び方の総当たりで作り、変数の並びの順に書く
import sys,itertools; sd=int(sys.argv[1]); out=sys.argv[2]; sys.argv=["x","1"]; sys.path.insert(0,"/home/user/enomoto_solver/analysis/control30_20261228"); import fuzz_switch as F
q=F.gen(sd); nx,k,T,form,M,A,b,e,x0,cx,cu,cw,bd=q; print("nx k T form",nx,k,T,form,"bd",bd); best=None
for s in itertools.product(range(k),repeat=T):
    # u は端点の総当たり (x の上限がないとき)
    for u in itertools.product((0.,1.),repeat=T):
        X=[x0]
        for t in range(T): X.append([sum(A[s[t]][i][j]*X[t][j] for j in range(nx))+b[s[t]][i]+e[i]*u[t] for i in range(nx)])
        if any(X[t][i]>up for (t,i),up in bd.items()): continue
        z=sum(cx[t][i]*X[t][i] for t in range(T+1) for i in range(nx))+sum(cu[t]*u[t]+cw[t][s[t]] for t in range(T))
        if best is None or z<best[0]: best=(z,s,u,X)
z,s,u,X=best; print(z,s,u); v=[a for r in X for a in r]+list(u)+[1.0 if s[t]==r else 0.0 for t in range(T) for r in range(k)]
if form==0:
    for t in range(T):
        for r in range(k):
            for i in range(nx): v.append(X[t+1][i]-e[i]*u[t] if s[t]==r else 0.0)
open(out,"w").write("\n".join(map(repr,v))+"\n"); print(len(v), F.truth(q)[0])

import sys; sys.path.insert(0,"/home/user/enomoto_solver/scripts"); K=sys.argv[1]; ratio=float(sys.argv[2]); N=int(sys.argv[3]); sys.argv=["x"]  # 比の線の見積もり: python3 tinyratio.py n|N 比 件数 (ENOMOTO_TINYCOEF=0 で)
import mip_fuzz_roundoff as m
fb=m.fb; L=2**-45; bad=[]
def clean(B):
    lo,up,c,it,R,l,u=B; Q=[]
    for r,a,b in zip(R,l,u):
        big=max(abs(v) for _,v in r)
        d=[(j,v) for j,v in r if v and abs(v)<=L and abs(v)<=ratio*big] if len(r)>1 else []
        if sum(abs(v)*max(abs(lo[j]),abs(up[j])) for j,v in d)<=1e-9: r=[t for t in r if t not in d]
        Q.append(r)
    return lo,up,c,it,Q,l,u
for s in range(N):
    A=m.gen(s); st,o,_=fb.highs(A)
    if st not in("Optimal","Infeasible"): continue
    a,oo,x=fb.ours(clean(m.noisy(A,s,K)))
    if a!=st.lower() or (st=="Optimal" and (abs(oo-o)>1e-5*(1+abs(o)) or fb.viol(A,x)[0]>1e-5)): bad.append((s,a,oo,o))
print("R",K,ratio,"誤答",len(bad),bad[:6])

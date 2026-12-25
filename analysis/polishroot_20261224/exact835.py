from fractions import Fraction as F
import itertools
src=open('analysis/highsfix_20261211/fuzz_smallcoef.py').read().split('def feasible')[0]
ns={'__name__':'x'};exec(src,ns)
lo,up,c,it,r,l,u=ns['gen'](835)
def solve(rel):  # 行 i の許し = rel × max(1, |右辺|)
    best=None
    for x in itertools.product(*[range(int(up[j])+1) for j in range(7)]):
        a,b=F(0),F(up[8]);ok=True
        for row,L,U in zip(r,l,u):
            d=F(rel)*max(F(1),F(max(abs(v) for v in (L,U) if abs(v)<1e300)))
            s=sum(F(v)*x[j] for j,v in row if j<7); k=[(j,F(v)) for j,v in row if j>=7]
            if not k: ok=not((L>-1e300 and s<F(L)-d) or (U<1e300 and s>F(U)+d))
            elif k[0][0]==8:
                v=k[0][1]
                for lim,isU in ((U,1),(L,0)):
                    if abs(lim)>1e300: continue
                    t=((F(lim)+(d if isU else -d))-s)/v
                    if (v>0)==bool(isU): b=min(b,t)
                    else: a=max(a,t)
            else: ok=s+k[0][1]*F(up[9])<=F(U)+d
            if not ok: break
        if not ok or a>b: continue
        z=sum(F(c[j])*x[j] for j in range(7))+F(c[7])*F(up[7])+F(c[8])*a
        if best is None or z<best[0]: best=(z,x,a,b)
    return best and (float(best[0]),best[1],float(best[2]),float(best[3]))
for d in ('0','1e-17','1e-16','1e-15','1e-14','1e-13','1e-11','1e-10','1e-9'): print(d,solve(d))

import sys; sys.argv=["x","0"]; sys.path.insert(0,"scripts")
import lp_fuzz_wide as W
p=W.gen(76,True); s,o,x=W.ours(p); lo,up,it,c,rows=p
print("OBJ",s,o)
for j in range(len(lo)):
    v=max(lo[j]-x[j],x[j]-up[j],abs(x[j]-round(x[j])) if it[j] else 0)
    if v>1e-9: print("COL",j,it[j],lo[j],up[j],x[j],v,"c",c[j])
for i,(r,l,u) in enumerate(rows):
    a=sum(v*x[j] for j,v in r); v=max(l-a,a-u)
    if v>1e-9: print("ROW",i,l,u,a,v,"max|a x|",max(abs(v*x[j]) for j,v in r))
print("VIOL",W.viol(p,x,1e-6))

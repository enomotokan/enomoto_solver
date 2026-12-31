import sys
x=[float(v) for v in open(sys.argv[1])]; prev=None; n=0
for l in open(sys.argv[2]):
    r,lab,b=l.rstrip("\n").split("\t"); B=[tuple(map(float,q.split(","))) for q in b.split(";") if q]
    if prev is None or len(prev)!=len(B): prev=[None]*len(B)
    if len(B)!=len(x): prev=B; continue
    for j,(q,p) in enumerate(zip(B,prev)):
        if q!=p and p is not None and max(q[0]-x[j],x[j]-q[1])>0 and q!=(0.0,0.0): print(r,lab,"x%d"%j,"%.17g %.17g"%q,"点",x[j],"外れ %.2e"%max(q[0]-x[j],x[j]-q[1])); n+=1
        if n>14: sys.exit()
    prev=B

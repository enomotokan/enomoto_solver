import sys; sys.path.insert(0,"/tmp/claude-0/s/879952414304/scratchpad"); import fuzz_frac as f
s=int(sys.argv[1]); up,it,x0,c,rows=f.gen(s)
o=[f"{len(up)} {len(rows)}"]+[f"0.0 {float(u)} {float(v)!r}"+(" i" if i else "") for u,v,i in zip(up,c,it)]
for r,l,u in rows: o.append(" ".join(["-inf" if l is None else repr(float(l)),"inf" if u is None else repr(float(u))]+[f"{j}:{float(v)!r}" for j,v in r]))
open(sys.argv[2],"w").write("\n".join(o)+"\n"); h=f.highs(up,it,c,rows); print(h,float(sum(a*b for a,b in zip(c,[f.F(x) for x in h]))),f.viol(up,h,rows))

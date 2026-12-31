import sys; sys.path.insert(0,"scripts"); import lp_fuzz_wide as w
p=w.gen(int(sys.argv[1]),False); s,o,x=w.ours(p); print("P",s,repr(o)); lo,up,it,c,rows=p
if len(sys.argv)>2:
    for i,(r,l,u) in enumerate(rows): print("P 行",i,r,l,u,"活動",sum(v*x[j] for j,v in r))

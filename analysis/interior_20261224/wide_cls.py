import sys,os,collections; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"../../scripts")); import lp_fuzz_wide as w
def go(N,st):
    c=collections.Counter(); ex=[]
    for s in range(st,st+N):
        p=w.gen(s,False); st_,o,x=w.ours(p); refs=[v for v in (w.highs(p,False),w.highs(p,True)) if v is not None]
        if st_!='optimal': c[st_]+=1; ex.append((s,st_)); continue
        if any(abs(o-v)<=1e-6*(1+abs(v)) for v in refs) or not refs: c['ok']+=1; continue
        z=w.viol(p,x,1e-6); 
        if z is not None and z<=min(refs)+1e-6*(1+abs(min(refs))): c['ok']+=1; continue
        lo,up,it,cc,rows=p
        v=max([0]+[max(l-xj,xj-u) for xj,l,u in zip(x,lo,up)]+[max(l-a,a-u)/max(1,max(abs(q) for _,q in r)) for r,l,u in rows for a in [sum(q*x[j] for j,q in r)]])
        rel=(o-min(refs))/(1+abs(min(refs))); c['optimal: '+('点が破れ' if z is None else '値の差')]+=1; ex.append((s,'%.1e'%rel,'%.1e'%v))
    print(dict(c)); print(ex[:30])
go(1500,0); go(1000,5000)

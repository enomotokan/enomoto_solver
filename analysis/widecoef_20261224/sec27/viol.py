"""種ごとに、返した点の行の破れを絶対・|右辺|・Σ|ax| に対する相対・当方の許容との比で出す。python3 viol.py 種,.. """
import sys
sys.path.insert(0,"/home/user/enomoto_solver/scripts")
import lp_fuzz_wide as w
for s in map(int,sys.argv[1].split(",")):
    p=w.gen(s,True); st,ob,x=w.ours(p); lo,up,it,c,rows=p
    print("seed",s,st,ob)
    if not x: continue
    fr=max(abs(v-round(v)) for v,i in zip(x,it) if i)
    for rd in (0,1):
        y=[float(round(v)) if i and rd else v for v,i in zip(x,it)]
        b=[]
        for k,(r,l,u) in enumerate(rows):
            a=sum(v*y[j] for j,v in r); d=max(l-a,a-u)
            if d>1e-9:
                R=l if l-a>a-u else u; mg=sum(abs(v*y[j]) for j,v in r)
                b.append((d,k,"等式" if l==u else "不等式",R,d/max(1,abs(R)),d/mg,max(abs(v) for _,v in r),d/(1e-6+1e-9*abs(R))))
        b.sort(reverse=True)
        print("  整数を丸める" if rd else f"  返した点 (端数の最大 {fr:.1e})")
        for t in b[:3]: print("    行 %2d %s 右辺 %.6g 破れ 絶対 %.3g 右辺比 %.3g Σ|ax| 比 %.3g 係数の最大 %.3g 許容との比 %.3f"%(t[1],t[2],t[3],t[0],t[4],t[5],t[6],t[7]))

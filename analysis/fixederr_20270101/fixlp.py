# 整数を固定した LP を当方・HiGHS で解き、元の行の破れを厳密に出す: fixlp.py 種 整数の点のファイル
import sys; from fractions import Fraction as F
sys.path.insert(0,"/home/user/enomoto_solver/scripts"); import lp_fuzz_wide as w
k=int(sys.argv[1]); p=w.gen(k,True); lo,up,it,c,rows=p; x=[float(v) for v in open(sys.argv[2])]
lo=[round(a) if i else l for l,i,a in zip(lo,it,x)]; up=[round(a) if i else l for l,i,a in zip(up,it,x)]
s,o,y=w.ours((lo,up,[False]*len(lo),c,rows)); print("P",s,repr(o))
for i,(r,l,u) in enumerate(rows):
    a=sum(F(v)*F(y[j]) for j,v in r); d=max(float(F(l)-a) if l>-1e300 else 0,float(a-F(u)) if u<1e300 else 0)
    if d>1e-10: print("P 行",i,"破れ %.3e"%d,"行の大きさ %.2e"%max(abs(v*y[j]) for j,v in r),"右辺",l,u)
for j in range(len(y)):
    d=max(lo[j]-y[j],y[j]-up[j])
    if d>0: print("P 列",j,"破れ %.3e"%d)

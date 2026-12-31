# HiGHS (ふつうの設定) の整数を固定した LP を有理数で解いた点を書き、当方の点と比べる
import sys; sys.path.insert(0,"scripts"); src=open(sys.argv[2]+"/m2.py").read().split("for k in map(int")[0]; exec(src)
t=open("analysis/widecoef_20261224/exact_fix.py").read(); a=t.index("def exact"); b=t.index("if __name__")
from fractions import Fraction as F
exec(t[a:b].replace("return ('opt',float(base-o2[N]))","y=[F(0)]*k\n    for i,q in enumerate(B):\n        if q<k: y[q]=T[i][N]\n    return ('opt',float(base-o2[N]),[F(round(xi[j])) if isint[j] else F(lo[j])+y[ix[j]] for j in range(n)])"))
k=int(sys.argv[1]); p=w.gen(k,True); lo,up,it,c,rows=p; st,o,x=hp(p,int(sys.argv[3]) if len(sys.argv)>3 else 0); s2,o2,y=w.ours(p)
r=exact(p,x); print("P 厳密",r[:2],"当方",s2,o2)
if len(r)>2:
    x=r[2]; open(f"{sys.argv[2]}/wit_{k}.txt","w").write("\n".join(repr(float(v)) for v in x))
    for j in range(len(lo)):
        if abs(float(x[j])-y[j])>1e-9: print("P 列",j,"整数" if it[j] else "連続",(lo[j],up[j]),"費用",c[j],"正",float(x[j]),"当方",y[j])

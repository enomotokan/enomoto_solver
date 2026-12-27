import sys; from fractions import Fraction as F
P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; g={}; full=open(P).read(); exec(full[:full.index('if len(sys.argv) > 3')],g)
lp,_=g['gen'](2576,True); lo,up,c,it,rows,l,u=lp
st,ob,x=g['ours'](lp,20)
if x is None: print('OUT',st,ob); sys.exit()
x=[F(round(v)) if i else F(v) for v,i in zip(x,it)]
b=max((float(max(F(l[i])-a if l[i]>-1e300 else 0,a-F(u[i]) if u[i]<1e300 else 0)),i) for i,a in enumerate(sum((F(v)*x[j] for j,v in r),F(0)) for r in rows))
print('OUT',st,ob,'破れ',b)

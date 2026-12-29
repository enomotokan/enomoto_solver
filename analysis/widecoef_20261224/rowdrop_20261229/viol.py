import sys,json
from fractions import Fraction as F
Q='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; s=int(sys.argv[1]); X=json.loads(sys.argv[2]); sys.argv=[Q,'1',str(s)]
g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0],Q,'exec'),g)
(lo,up,c,it,rows,l,u),_=g['gen'](s,True); print('費用',c,'範囲',list(zip(lo,up)),'整数',it)
for r,a,b in zip(rows,l,u):
    v=sum(F(k)*F(X[j]) for j,k in r); print(a,b,r,'値 %.17g 破れ %.3e 大きさ %.1e'%(float(v),float(max(F(a)-v if a>-1e300 else -1,v-F(b) if b<1e300 else -1)),sum(abs(k*X[j]) for j,k in r)))

"""vio.py 種 回数 : 4T で解き、返った点の行の破れ (有理数) と契約の幅 1e-6+8eps sum|ax| の比の最大を、値ごとに出す"""
import sys,os; s,k=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; os.environ['ENOMOTO_MIP_REL_GAP']='1e-9'; os.environ['ENOMOTO_MIP_THREADS']='4'
sys.path.insert(0,'/tmp/claude-0/s/690987479085/scratchpad/bf')
from ewlib import *
from fractions import Fraction as Q
lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; D={}
for _ in range(k):
    r=gs['ours'](lp,30.0)
    if not r[2]: continue
    w=0;wi=-1;vv=0
    for i,(row,a,b) in enumerate(zip(rows,rl,ru)):
        v=sum(Q(t)*Q(r[2][j]) for j,t in row); m=float(sum(abs(Q(t)*Q(r[2][j])) for j,t in row))
        d=float(max(Q(a)-v if a>-1e300 else Q(0),v-Q(b) if b<1e300 else Q(0),Q(0))); q=d/(1e-6+8*2.22e-16*m)
        if q>w: w,wi,vv=q,i,d
    D.setdefault((r[0],round(r[1],4)),[0,w,wi,vv,r[2]]); D[(r[0],round(r[1],4))][0]+=1
for t,v in sorted(D.items(),key=lambda e:-e[1][0])[:6]: print('点',t,'回数',v[0],'比',v[1],'行',v[2],'破れ',v[3],v[4])

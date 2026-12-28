"""two.py 種 回数: 4T で同じ種を回数だけ解き、答えごとに整数の組の厳密な最適 (行の緩め 0・1e-10・1e-9・1e-8・1e-6) を出す。4T の揺れが境目か誤答かの判定"""
import sys,os; s,k=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; os.environ['ENOMOTO_MIP_REL_GAP']='1e-9'; os.environ['ENOMOTO_MIP_THREADS']='4'
sys.path.insert(0,'/tmp/claude-0/s/690987479085/scratchpad/bf')
from ewlib import *
from collections import Counter
lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; p=(lo,up,it,c,list(zip(rows,rl,ru))); C=Counter(); X={}
for _ in range(k):
    r=gs['ours'](lp,30.0); t=(r[0],r[2] and tuple(round(r[2][j]) for j in range(len(c)) if it[j])); C[t]+=1; X[t]=(r[1],r[2])
for t,n in C.most_common():
    print('答え',n,t[0],X[t][0],t[1],{e:fix(p,X[t][1],F(e)) for e in ('0','1e-10','1e-9','1e-8','1e-6')} if X[t][1] else '',flush=True)

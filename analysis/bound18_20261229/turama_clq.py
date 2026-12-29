"""turama: 組 S (x_i <= Σ_{S\\i} x、Σ_S <= 2) の行を、長い集合詰めの衝突で強める: 極大クリーク A⊂S ごとに Σ_A x <= Σ_{S\\A} x。
python3 turama_clq.py 出力.mps"""
import sys, collections, itertools, time
from mlib import *
h=load('neos-3555904-turama'); a=arrays(h); R=rows_of(a); t0=time.time()
mem=collections.defaultdict(set)
for i,(c,v) in enumerate(R):
    if a['ru'][i]==1 and (v==1).all() and len(c)>1:
        for j in c.tolist(): mem[j].add(i)
G=[R[i][0].tolist() for i in range(a['m']) if a['ru'][i]==2 and (R[i][1]>0).all() and len(R[i][0])>2]
def cliques(S):  # Bron-Kerbosch (S は 20 列ほどまで)
    adj={i:{j for j in S if j!=i and mem[i]&mem[j]} for i in S}; out=[]
    def bk(r,p,x):
        if not p and not x: out.append(r); return
        u=max(p|x,key=lambda q:len(adj[q]&p))
        for q in list(p-adj[u]): bk(r|{q},p&adj[q],x&adj[q]); p=p-{q}; x=x|{q}
    bk(set(),set(S),set()); return out
nr=0; flow=0; seen=set(); zero=0
for S in G:
    if len(S)>60: continue
    C=cliques(S)
    if len(C)==2 and len(C[0])+len(C[1])==len(S): flow+=1
    if len(C)==1: zero+=1
    for A in C:
        if len(A)<2: continue
        B=[j for j in S if j not in A]; k=(frozenset(A),frozenset(B))
        if k in seen: continue
        seen.add(k); h.addRow(-highspy.kHighsInf,0.0,len(S),np.array(list(A)+B,dtype=np.int32),np.array([1.]*len(A)+[-1.]*len(B))); nr+=1
print('組',len(G),'2 つのクリークに割れる組',flow,'1 つのクリーク (全部 0)',zero,'足した行',nr,round(time.time()-t0,1),'s',flush=True)
if len(sys.argv)>1: h.writeModel(sys.argv[1])
print('LP 元',lpval(load('neos-3555904-turama')),flush=True); print('LP 強め',lpval(h),flush=True)

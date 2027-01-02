"""rococoB10: 地点の集まりの切り口ごとの最小費用の行 (行の形だけから弧・地点を読む)"""
import sys; sys.path.insert(0,'.')
from lib import *
import itertools,time
import rowblk as rb
p='rococoB10-011000'; m=read(f'../mps/{p}.mps.gz'); C=m['A']; A=C.tocsr(); n=len(m['c']); opt=19449.
row=lambda i:(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]]); ln=np.diff(A.indptr); I=m['I']; B=I&(m['ub']==1)
cap=[i for i in range(A.shape[0]) if m['ru'][i]==INF and m['rl'][i]==0 and ln[i]>=10]; fix={int(row(i)[0][0]) for i in range(A.shape[0]) if ln[i]==1 and m['ru'][i]==0}
arc={};capv=[];dem={}
for a,i in enumerate(cap):
    j,v=row(i); q=[k for k in j if not B[k]]; capv.append(int(q[0]))
    for k,w in zip(j,v):
        if B[k]: arc[int(k)]=a; dem[int(k)]=-w
cons=[i for i in range(A.shape[0]) if ln[i]>=4 and m['rl'][i]==m['ru'][i] and all(int(k) in arc for k in row(i)[0])]
print('容量の行',len(cap),'容量の列',len(set(capv)),'流れの行',len(cons),'固定 0',len(fix))
# 需要 = 流れの行を列でつないだ成分
par={i:i for i in cons}
def f(a):
    while par[a]!=a: par[a]=par[par[a]]; a=par[a]
    return a
for k in arc:
    r=[int(i) for i in C.indices[C.indptr[k]:C.indptr[k+1]] if int(i) in par]
    for b in r[1:]: par[f(r[0])]=f(b)
K=collections.defaultdict(list)
for i in cons: K[f(i)].append(i)
print('需要',len(K),'行の数',collections.Counter(map(len,K.values())))
# 地点: 行 i の弧の集合 (+ と −) が一致するもの
star=collections.defaultdict(set)
for k,L in K.items():
    for i in L:
        for j,v in zip(*row(i)): star[i].add(arc[int(j)])
und={}
for a,c in enumerate(capv): und.setdefault(c,[]).append(a)
E={a:c for a,c in enumerate(capv)}; nodes=[]
for i in cons:
    s={E[a] for a in star[i]}
    for N in nodes:
        if len(N['e']&s)>=2: N['e']|=s; N['r'].append(i); break
    else: nodes.append(dict(e=set(s),r=[i]))
print('地点',len(nodes),[(len(N['e']),len(N['r'])) for N in nodes][:12])
v,x,pi=rb.lpx(m); k,xs=rb.best(p,m); print('LP',v,'最適',k[1]); cost=[j for j in range(n) if m['c'][j]]; print('費用の列',len(cost),[m['cn'][j] for j in cost][:3])
np.save('ro_nodes.npy',np.array([0]))
import pickle; pickle.dump(dict(nodes=nodes,K=dict(K),arc=arc,dem=dem,capv=capv),open('ro.pkl','wb'))
j=capv[0];
def show(j,d=0):
    for i in C.indices[C.indptr[j]:C.indptr[j+1]]: a,b=row(i); print('  '*d,' '.join(f"{w:+g}{m['cn'][k]}" for k,w in list(zip(a,b))[:12]),m['rl'][i],m['ru'][i])
show(j); show(int(row([i for i in C.indices[C.indptr[j]:C.indptr[j+1]] if m['rl'][i]==m['ru'][i]][0])[0][0]),1)
show(cost[0])

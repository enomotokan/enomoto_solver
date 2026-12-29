"""kakapo (1 機械・57 作業): 順序の 0-1 y_ij (i が j より前) の強い定式化を足して LP を見る。
g_ij = i が前のときの s_j - s_i の下限 (元の 4 本の行から)。p_i = min_j g_ij。
 (e) y_ij + y_ji = 1 (両方の行から必ず成り立つ対だけ)、(o) s_j >= Σ_i p_i y_ij、(t) 三角 y_ij + y_jk + y_ki <= 2、(c) 目的の列の C_j と同じ向き
python3 kakapo_so.py 腕(文字の組) [出力.mps]"""
import sys, collections, itertools
from mlib import *
arm=sys.argv[1]; h=load('neos-5107597-kakapo'); a=arrays(h); R=rows_of(a); INF=highspy.kHighsInf
Q=collections.defaultdict(list)
for i,(c,v) in enumerate(R):
    b=[(j,x) for j,x in zip(c.tolist(),v) if a['integ'][j]]; k=[(j,x) for j,x in zip(c.tolist(),v) if not a['integ'][j]]
    if b: p=next(j for j,x in k if x>0); q=next(j for j,x in k if x<0); Q[frozenset((p,q))].append((q,p,b[0][0],b[0][1],a['rl'][i]))  # s_p - s_q + x*y >= rl
Y={}; gap={}; sym=set()
for k,L in Q.items():
    for q,p,y,x,r in L:
        v1=r-x  # y=1 のとき
        v0=r    # y=0 のとき
        on = v1 if x<0 else v0  # 効く側
        yv = 1 if x<0 else 0
        gap.setdefault((q,p),[]).append((y,yv,on))
    for (q,p) in (tuple(k),tuple(k)[::-1]):
        ys={y for y,yv,on in gap[(q,p)] if yv==1}; Y[(q,p)]=ys.pop()
bad=0
for k in Q:
    i,j=tuple(k); g=gap[(i,j)]; g2=gap[(j,i)]
    # y_ij=0 なら s_i - s_j >= on (j が前)、y_ji=0 なら i が前。両方 1 / 両方 0 が矛盾するか
    y=Y[(i,j)]; z=Y[(j,i)]
    f1=max(on for yy,yv,on in g if yv==1); f2=max(on for yy,yv,on in g2 if yv==1)
    e1=[on for yy,yv,on in g if yv==0]; e2=[on for yy,yv,on in g2 if yv==0]
    if e1 and e2 and min(f1,f2,*e1,*e2)>0: sym.add(k)
    else: bad+=1
G={(q,p):max(on for _,_,on in L) for (q,p),L in gap.items()}
S=sorted({i for k in Q for i in k}); pmin={i:min(G[(i,j)] for j in S if j!=i) for i in S}
print('作業',len(S),'対',len(Q),'y+y=1 が言える対',len(sym),'Σp',sum(pmin.values()),'p',[int(pmin[i]) for i in S][:20])
def add(lo,hi,t):
    h.addRow(lo,hi,len(t),np.array([j for j,_ in t],dtype=np.int32),np.array([float(x) for _,x in t]))
if 'e' in arm:
    for k in sym: i,j=tuple(k); add(1,1,[(Y[(i,j)],1),(Y[(j,i)],1)])
par={i:i for i in S}
def f(x):
    while par[x]!=x: x=par[x]
    return x
for (i,j),g in G.items():
    if g>1.5: par[f(i)]=f(j)
M=collections.defaultdict(list)
for i in S: M[f(i)].append(i)
full=all(G[(i,j)]>1.5 for m in M.values() for i in m for j in m if i!=j)
pm={i:min([G[(i,j)] for j in m if j!=i] or [0]) for m in M.values() for i in m}
print('機械',[len(m) for m in M.values()],'機械の中は全部の対がある',full,'Σp',[int(sum(pm[i] for i in m)) for m in M.values()])
# 頭 (鎖の最長路): 連続列どうしの行から
head={j:0.0 for j in range(a['n']) if not a['integ'][j]}
for _ in range(80):
    for i,(c,v) in enumerate(R):
        if len(c)==2 and not a['integ'][c].any() and a['rl'][i]>-1e20:
            p=c[0] if v[0]>0 else c[1]; q=c[1] if v[0]>0 else c[0]; head[p]=max(head[p],head[q]+a['rl'][i])
if 'o' in arm:
    for m in M.values():
        r=min(head[i] for i in m)
        for j in m: add(r,INF,[(j,1)]+[(Y[(i,j)],-pm[i]) for i in m if i!=j])
if 'p' in arm: # 組の中の対の強い形: s_j - s_i >= Σ_k p_k (y_ik + y_kj - 1) + g y_ij - M(1-y_ij) は省き、2 作業の形だけ
    pass
if 'g' in arm: # s_j - s_i >= g_ij y_ij ... + Σ_k p_k (y_ik + y_kj - 1) は (n^3) なので使わない
    pass
if 't' in arm:
  for m in (M.values() if 'T' not in arm else [S]):
    for i,j,k in itertools.combinations(m,3):
        add(-INF,2,[(Y[(i,j)],1),(Y[(j,k)],1),(Y[(k,i)],1)]); add(-INF,2,[(Y[(j,i)],1),(Y[(k,j)],1),(Y[(i,k)],1)])
if len(sys.argv)>2: h.writeModel(sys.argv[2])
print(arm,'LP',lpval(h),flush=True)

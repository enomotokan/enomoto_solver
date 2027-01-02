"""app1-2: 空の判定の余裕、固定・対・凸包の形の根の LP、全体の LP の試し固定 (x_g=1 で実行不能) との突き合わせ、MPS の書き出し"""
from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/app1-2.pkl','rb')); G,w,emp,box,conf=pickle.load(open(f'{W}/w/app_poly.pkl','rb')); DD={t:D for t,D,_ in G}
def marg(D):   # min_w max_k D w (正なら空)
    k=len(D); M=sp.csc_matrix(np.vstack([np.r_[np.ones(5),0],np.c_[D,-np.ones(k)]])); q=dict(A=M,c=np.r_[np.zeros(5),1.],lb=np.r_[np.zeros(5),-1.],ub=np.ones(6),rl=np.r_[1,np.full(k,-INF)],ru=np.r_[1,np.zeros(k)],I=np.zeros(6,bool)); return lp(q)[0]
mg=sorted(marg(DD[t]) for t in emp); print('空の余裕 (小さい順)',[f'{v:.2g}' for v in mg[:12]],'中央',mg[len(mg)//2]); mb=sorted(-marg(DD[t]) for t in box); print('空でない組の内側の広さ (小さい順)',[f'{v:.2g}' for v in mb[:8]],flush=True)
q=dict(m); q['ub']=m['ub'].copy(); q['ub'][emp]=0; print('元',lp(m)[:2],'固定だけ',lp(q)[:2],flush=True)
# 極大クリーク (貪欲)
adj=collections.defaultdict(set)
for a,b in conf: adj[a].add(b); adj[b].add(a)
left={frozenset(e) for e in conf}; C=[]
while left:
    a,b=min(map(sorted,left)); K=[a,b]; c=adj[a]&adj[b]
    while c: v=max(c,key=lambda v:len(adj[v]&c)); K.append(v); c&=adj[v]
    C.append(K); left-={frozenset((x,y)) for x in K for y in K if x<y}
n=len(m['c'])
def add(q,rows,lo,hi,extra=0,ub=None):
    M=sp.lil_matrix((len(rows),q['A'].shape[1]+extra))
    for i,r in enumerate(rows):
        for j,v in r.items(): M[i,j]=v
    A=sp.hstack([q['A'],sp.csc_matrix((q['A'].shape[0],extra))]) if extra else q['A']; z=dict(q); z['A']=sp.vstack([A,M.tocsc()]).tocsc(); z['rl']=np.r_[q['rl'],lo]; z['ru']=np.r_[q['ru'],hi]; z['rn']=q['rn']+[f'nr{len(q["rn"])+i}' for i in range(len(rows))]
    if extra: z['c']=np.r_[q['c'],np.zeros(extra)];z['lb']=np.r_[q['lb'],np.zeros(extra)];z['ub']=np.r_[q['ub'],np.ones(extra)];z['I']=np.r_[q['I'],np.zeros(extra,bool)];z['cn']=q['cn']+[f'nc{i}' for i in range(extra)]
    return z
k=add(q,[{j:1. for j in K} for K in C],[-INF]*len(C),[1.]*len(C)); print('クリーク',len(C),collections.Counter(map(len,C)),'固定+クリーク',lp(k)[:2],flush=True)
R=[];lo=[];hi=[];e0=n
for s,t in enumerate(sorted(box)):
    b=e0+5*s; R.append({**{b+e:1. for e in range(5)},t:-1.});lo.append(0.);hi.append(0.)
    for e in range(5): R.append({b+e:1.,w[e]:-1.});lo.append(-INF);hi.append(0.)
    D=DD[t]
    for r in D: R.append({b+e:100*v for e,v in enumerate(r) if v});lo.append(-INF);hi.append(0.)
H=add(k,R,lo,hi,5*len(box)); print('固定+クリーク+凸包 (列 +%d・行 +%d)'%(5*len(box),len(R)),lp(H)[:2],flush=True); H0=add(m,R,lo,hi,5*len(box)); print('凸包だけ (固定なし、空の組は外)',lp(H0)[:2])
write(q,f'{W}/w/app_fix.mps'); write(k,f'{W}/w/app_fixclq.mps'); write(H,f'{W}/w/app_hull.mps'); print('大きさ',stat(hpre(q)),stat(hpre(H)))

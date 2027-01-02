"""traininstance2: 値 v が 1 つだけ選ばれる (z_v = 0 の列がちょうど 1 本) とき、s >= v t - M z_v・s <= v t + M z_v を和にまとめる:
s >= Σ v L (1-z_v)、s <= Σ v U (1-z_v)、さらに s - v0 t の形 (v0 ごとに): s >= v0 t - Σ_v (v0-v)+ U (1-z_v) + Σ_v (v-v0)+ L (1-z_v)"""
from lib import *; import pickle
h=pickle.load(open('ti2_gh.pkl','rb')); A=h['A'].tocsr(); n=A.shape[1]; D=collections.defaultdict(dict); ix={c:j for j,c in enumerate(h['cn'])}
for i in range(A.shape[0]):
    r=A.indices[A.indptr[i]:A.indptr[i+1]]; v=A.data[A.indptr[i]:A.indptr[i+1]]
    if len(r)!=3: continue
    b=[k for k in range(3) if h['ub'][r[k]]==1]; s=[k for k in range(3) if h['c'][r[k]]!=0]
    if len(b)==1 and len(s)==1 and h['ru'][i]==0:
        t=3-b[0]-s[0]; D[int(r[s[0]]),int(r[t])].setdefault(int(r[b[0]]),-v[t]/v[s[0]])
# 値 0 の列も拾う: -Σ z = -(k-1) の行
R=[];C=[];V=[];lo=[];hi=[];k=0
for (s,t),T in D.items():
    L,U=h['lb'][t],h['ub'][t]; row=max((i for i in range(A.shape[0]) if h['rl'][i]==h['ru'][i] and set(T)<=set(A.indices[A.indptr[i]:A.indptr[i+1]])),key=lambda i:-(A.indptr[i+1]-A.indptr[i]))
    J=A.indices[A.indptr[row]:A.indptr[row+1]]; X=A.data[A.indptr[row]:A.indptr[row+1]]; assert (abs(X)==1).all() and abs(h['rl'][row])==len(J)-1; val={int(j):T.get(int(j),0.) for j in J}
    vs=sorted(set(val.values())); print(h['cn'][s],h['cn'][t],'値',len(vs),vs[:3],vs[-2:],'t',L,U)
    for v0 in vs:
        for up in (0,1):   # up=0: s - v0 t >= Σ_v w_v min_t (v-v0)t ; up=1: <= max
            f=(lambda d: d*L if d>0 else d*U) if not up else (lambda d: d*U if d>0 else d*L)
            c={j:f(v-v0) for j,v in val.items()}; tot=sum(c.values())   # w=1-z: s - v0 t - Σ c(1-z) >= 0
            for j,a in c.items():
                if a: R.append(k);C.append(j);V.append(a)
            R+=[k,k];C+=[s,t];V+=[1.,-v0 if v0 else 0.]; lo.append(tot if not up else -INF); hi.append(INF if not up else tot); k+=1
M=sp.csr_matrix((V,(R,C)),shape=(k,n)); M.eliminate_zeros(); q=dict(h); q['A']=sp.vstack([A,M]).tocsc(); q['rl']=np.r_[h['rl'],lo]; q['ru']=np.r_[h['ru'],hi]; q['rn']=h['rn']+[f'E{i}' for i in range(k)]
print('足した行',k,'LP',lp(h)[:2],'→',lp(q)[:2]);
old=[i for i in range(A.shape[0]) if A.indptr[i+1]-A.indptr[i]==3 and h['ru'][i]==0 and any(h['c'][j] for j in A.indices[A.indptr[i]:A.indptr[i+1]])]
keep=np.ones(len(q['rl']),bool); keep[old]=False; z=dict(q); z['A']=q['A'].tocsr()[keep].tocsc(); z['rl']=q['rl'][keep]; z['ru']=q['ru'][keep]; z['rn']=[x for x,w in zip(q['rn'],keep) if w]
# v0 の行だけで s = v t が出る (選ばれた v0 で両側が 0) ので、もとの大 M の行は捨ててよい
g=hpre(z); print('もとの大 M を捨てる',stat(g),'LP',lp(g)[:2]); write(g,'ti2_e.mps'); pickle.dump(g,open('ti2_e.pkl','wb'))

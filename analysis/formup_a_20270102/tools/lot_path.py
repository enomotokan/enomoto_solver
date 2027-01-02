"""lotsize: 品種ごとに、期の道の形。節点 U_u (需要 u の始まり)、T_t (期 t の生産)。ψ_{u,t} (u<=t): 期 t の生産が u..t-1 の品切れをまかなう、φ_{t,r} (r>=t-1... r=t-1 は空にしない: 生産した期の需要 t は必ず自分でまかなう): t..r をまかなう。
道 U_1 -> ... -> U_{n+1}。y_t = Σ_u ψ_{u,t} = Σ_r φ_{t,r}。Σ_t y <= 1 (期ごと)、Σ (t-u) ψ <= 12 (品切れの期の数)。python3 lot_path.py [上界]"""
from lib import *; import pickle,os,sys,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/lotsize.pkl','rb')); c=m['c']; K,T=5,120; d=m['rl'][:600].reshape(K,T); UB=float(sys.argv[1]) if len(sys.argv)>1 else None; T0=time.time()
pc=c[:600].reshape(K,T); bc=c[600:1195].reshape(K,T-1); sc=c[1195:1790].reshape(K,T-1); fc=c[1790:2390].reshape(K,T)
print('総需要',d.sum(1),'容量',sorted({-v for v in m['A'].tocsc()[:,1790:2390].data if v<0}))
# 行: 品種 k の U_u (T+1 本、最後は省く)・T_t
R=[];C=[];V=[];cost=[];nm=[];info=[]; row=lambda k,w,t:(k*2*T)+(0 if w=='U' else T)+t; nr=K*2*T; cap=nr; lim=nr+T; L=12
for k in range(K):
    D=np.r_[0,np.cumsum(d[k])]
    for t in range(T):
        # ψ: u=t-l
        a=0.; q=0.
        for l in range(0,min(L,t)+1):
            if l: u=t-l; q+=d[k][u]; a+=bc[k][u]*(D[u+1]-D[t-l]) if 0 else 0
            u=t-l; z=sum(bc[k][v]*(D[v+1]-D[u]) for v in range(u,t))  # 期 v の終わりの品切れ = u..v の需要の和
            j=len(cost); cost.append(z+pc[k][t]*(D[t]-D[u])); nm.append(f'psi_{k}_{u}_{t}'); info.append((k,0,u,t))
            R+=[row(k,'U',u),row(k,'T',t)];C+=[j,j];V+=[1.,-1.]
            if l: R.append(lim+k);C.append(j);V.append(float(l))
        z=0.
        for r in range(t,T):    # t..r をまかなう: 期 v の終わりの在庫 = v+1..r の需要
            z+= d[k][r]*sc[k][t:r].sum()
            j=len(cost); cost.append(fc[k][t]+pc[k][t]*(D[r+1]-D[t])+z); nm.append(f'phi_{k}_{t}_{r}'); info.append((k,1,t,r))
            R+=[row(k,'T',t),cap+t];C+=[j,j];V+=[1.,1.]
            if r+1<T: R.append(row(k,'U',r+1));C.append(j);V.append(-1.)
n=len(cost); N=lim+K; rl=np.zeros(N);ru=np.zeros(N)
for k in range(K): rl[row(k,'U',0)]=ru[row(k,'U',0)]=1.
rl[cap:]=-INF; ru[cap:cap+T]=1.; ru[lim:]=12.
q=dict(A=sp.csc_matrix((V,(R,C)),shape=(N,n)),c=np.array(cost),lb=np.zeros(n),ub=np.ones(n),rl=rl,ru=ru,I=np.ones(n,bool),cn=nm,rn=[f'r{i}' for i in range(N)],off=0.,sense=highspy.ObjSense.kMinimize)
print(stat(q)); t=time.time(); r=lp(q); print('道の形の LP',r[:2],round(time.time()-t,2),'秒',flush=True)
if UB:
    k=(r[3]<=UB-r[0]+1)&1==1; k=np.asarray(k,bool); print('被約費用で残る列',k.sum()); q=dict(q,A=q['A'][:,k],c=q['c'][k],lb=q['lb'][k],ub=q['ub'][k],I=q['I'][k],cn=[a for a,b in zip(nm,k) if b])
write(q,f"{W}/w/lot_path{'_ub' if UB else ''}.mps")

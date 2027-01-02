"""小さい乱数の lotsize 型 (品種 K、期 T、期ごとに 1 品種、品切れの期は L 回まで、費用は乱数) で、元の MIP と道の形の最適値を比べる (行列は lotsize と同じ作り)。費用は負・期で上下するものも含む。python3 lot_fuzz.py 件数 秒"""
from lib import *; import sys,time
def orig(K,T,L,d,pc,bc,sc,fc):
    n=K*T*2+K*(T-1)*3; X=lambda k,t:k*T+t; B=lambda k,t:K*T+k*(T-1)+t; S=lambda k,t:K*T+K*(T-1)+k*(T-1)+t; Y=lambda k,t:K*T+2*K*(T-1)+k*T+t; Z=lambda k,t:2*K*T+2*K*(T-1)+k*(T-1)+t
    rows=[];rl=[];ru=[]
    for k in range(K):
        M=d[k].sum()
        for t in range(T):
            r={X(k,t):1.}
            if t<T-1: r[B(k,t)]=1.; r[S(k,t)]=-1.
            if t: r[B(k,t-1)]=-1.; r[S(k,t-1)]=1.
            rows.append(r);rl.append(d[k][t]);ru.append(d[k][t]); rows.append({X(k,t):1.,Y(k,t):-float(M)});rl.append(-INF);ru.append(0.)
        for t in range(T-1): rows.append({B(k,t):1.,Z(k,t):-float(M)});rl.append(-INF);ru.append(0.)
        rows.append({Z(k,t):1. for t in range(T-1)});rl.append(-INF);ru.append(float(L))
    for t in range(T): rows.append({Y(k,t):1. for k in range(K)});rl.append(-INF);ru.append(1.)
    c=np.r_[pc.ravel(),bc.ravel(),sc.ravel(),fc.ravel(),np.zeros(K*(T-1))]; I=np.r_[np.zeros(K*T+2*K*(T-1),bool),np.ones(K*T+K*(T-1),bool)]
    return rows,rl,ru,c,I,np.where(I,1.,INF)
def path(K,T,L,d,pc,bc,sc,fc):
    rows=collections.defaultdict(dict); c=[]; j=0
    for k in range(K):
        for t in range(T):
            for u in range(max(0,t-L),t+1):
                c.append(sum(bc[k][v]*d[k][u:v+1].sum() for v in range(u,t))+pc[k][t]*d[k][u:t].sum()); rows['U',k,u][j]=1.; rows['T',k,t][j]=-1.
                if t>u: rows['L',k][j]=float(t-u)
                j+=1
            for r in range(t,T):
                c.append(fc[k][t]+pc[k][t]*d[k][t:r+1].sum()+sum(sc[k][v]*d[k][v+1:r+1].sum() for v in range(t,r))); rows['T',k,t][j]=1.; rows['C',t][j]=1.
                if r+1<T: rows['U',k,r+1][j]=-1.
                j+=1
    for k in range(K):      # 需要 0 の期は飛ばしてよい: U_u -> U_{u+1} (費用 0)
        for u in range(T):
            if d[k][u]==0:
                c.append(0.); rows['U',k,u][j]=1.
                if u+1<T: rows['U',k,u+1][j]=rows['U',k,u+1].get(j,0)-1.
                j+=1
    K_=list(rows); rl=[-INF if a[0] in 'CL' else float(a[0]=='U' and a[2]==0) for a in K_]; ru=[1. if a[0]=='C' else float(L) if a[0]=='L' else float(a[0]=='U' and a[2]==0) for a in K_]; n=j
    return [rows[a] for a in K_],rl,ru,np.array(c),np.ones(n,bool),np.ones(n)
def solve(P):
    rows,rl,ru,c,I,ub=P; R=[i for i,r in enumerate(rows) for _ in r]; C=[j for r in rows for j in r]; V=[v for r in rows for v in r.values()]
    q=dict(A=sp.csc_matrix((V,(R,C)),shape=(len(rows),len(c))),c=np.array(c,float),lb=np.zeros(len(c)),ub=ub,rl=np.array(rl),ru=np.array(ru),I=I); h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('mip_rel_gap',0.); h.setOptionValue('mip_abs_gap',1e-9); h.passModel(toh(q)); h.run(); s=h.modelStatusToString(h.getModelStatus()); return s,(h.getInfo().objective_function_value if s=='Optimal' else None)
rng=np.random.default_rng(int(sys.argv[3])); nz=0; t0=time.time(); n=bad=inf=0; worst=0
while n<int(sys.argv[1]) and time.time()-t0<float(sys.argv[2]):
    K=int(rng.integers(1,4)); T=int(rng.integers(K,8)); L=int(rng.integers(0,4)); z=int(rng.integers(0,2)); d=rng.integers(1-z*int(rng.integers(0,2)),12,(K,T)); d[:,0]+=(d.sum(1)==0)
    a=(K,T,L,d,rng.integers(0,6,(K,T)),rng.integers(0,6,(K,T-1)),rng.integers(0,6,(K,T-1)),rng.integers(0,60,(K,T)))
    s,v=solve(orig(*a)); s2,v2=solve(path(*a)); n+=1; nz+=bool((d==0).any())
    if s!=s2 or (v is not None and abs(v-v2)>1e-5*max(1,abs(v))): bad+=1; print('違う',K,T,L,'需要0あり',(d==0).any(),s,v,s2,v2) if bad<8 else 0
    inf+=v is None
print('件数',n,'うち需要 0 あり',nz,'違い',bad,'実行不能',inf,'秒',round(time.time()-t0,1))

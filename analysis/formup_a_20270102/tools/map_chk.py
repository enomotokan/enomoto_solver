"""支配点の式の確かめ: (1) 元の map10 の上で閉包を求め、公開の最適解が x_v <= x_a を破らない (2) 乱数の小さい and-or の問題 (y は 0-1、x は連続) で、足しても最適値が変わらない"""
from lib import *; import pickle,os,time,sys
W=os.environ['W']
def doms(nc,rows,lim=None):    # rows: (v, 組)。a を 0 にすると 0 になる列
    occ=collections.defaultdict(list)
    for r,(v,q) in enumerate(rows):
        for u in q: occ[u].append(r)
    out={}
    for a in range(nc):
        dead={a};st=[a];cnt={}
        while st:
            u=st.pop()
            for r in occ[u]:
                v,q=rows[r]; cnt[r]=cnt.get(r,0)+1
                if cnt[r]==len(q) and v not in dead: dead.add(v);st.append(v)
        if len(dead)>1: out[a]=dead-{a}
    return out
if sys.argv[1]=='opt':
    m,_=pickle.load(open(f'{W}/w/map10.pkl','rb')); A=m['A'].tocsr(); x=np.load(f'{W}/w/map10.opt.npy'); R=[]; t=time.time(); 
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
        if len(J)<2 or m['rl'][i]==m['ru'][i]: continue
        if m['rl'][i]==0: V=-V
        elif m['ru'][i]!=0: continue
        p=J[V>0]
        if len(p)==1 and (abs(V)==1).all(): R.append((int(p[0]),tuple(map(int,J[V<0]))))
    D=doms(len(x),R); print('元の問題: 支配する列',len(D),'対',sum(map(len,D.values())),'最大の破れ',max((x[list(S)].max()-x[a]) for a,S in D.items()),'x が整数か',abs(x-np.round(x)).max(),'秒',round(time.time()-t,1))
else:
    rng=np.random.default_rng(3); t0=time.time(); n=bad=st=0
    while time.time()-t0<40:
        ny=int(rng.integers(2,7)); nx=int(rng.integers(4,14)); rows=[]; src=int(rng.integers(1,3))
        for v in range(nx):
            if rng.random()<.8: rows.append((ny+v,(int(rng.integers(ny)),)))
            if v>=src: k=int(rng.integers(1,min(v,3)+1)); rows.append((ny+v,tuple(ny+int(u) for u in rng.choice(v,k,replace=False))))
            if v>=src and rng.random()<.2: k=int(rng.integers(1,min(v,3)+1)); rows.append((ny+v,tuple(ny+int(u) for u in rng.choice(v,k,replace=False))))
        N=ny+nx; c=np.r_[np.zeros(ny),-rng.integers(0,5,nx)].astype(float); w=rng.integers(1,9,ny).astype(float); b=float(rng.integers(1,int(w.sum())+1))
        def sol(ex,rel=False):
            Q=rows+ex; M=sp.lil_matrix((len(Q)+1,N))
            for i,(v,q) in enumerate(Q):
                M[i,v]=1.
                for u in q: M[i,u]-=1.
            M[len(Q),:ny]=w; q=dict(A=M.tocsc(),c=c,lb=np.zeros(N),ub=np.ones(N),rl=np.full(len(Q)+1,-INF),ru=np.r_[np.zeros(len(Q)),b],I=np.r_[np.ones(ny,bool),np.zeros(nx,bool)])
            if rel: return lp(q)[0]
            h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.passModel(toh(q)); h.run(); return h.getInfo().objective_function_value
        ex=[(v,(a,)) for a,S in doms(N,rows).items() for v in S]; a,b_=sol([]),sol(ex); n+=1; bad+=abs(a-b_)>1e-6; st+=sol(ex,True)>sol([],True)+1e-6
    print('乱数',n,'違い',bad,'LP が強くなった',st)

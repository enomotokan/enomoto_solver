"""map10: 到達の点の切断の分離。x_d <= Σ_{u∈C} x_u (C は出発点と d を分ける点の組)。同じ y の点が C に 2 つ以上なら Σ x_u の代わりに y_z でまとめる。
列は v ごとに点の容量 x_v の最大流 (Dinic)。python3 map_cut.py 秒 まとめ(0/1)"""
from lib import *; import pickle,os,time,sys,warnings; warnings.filterwarnings('ignore')
from scipy.sparse.csgraph import maximum_flow,connected_components
W=os.environ['W']; TL=float(sys.argv[1]); GR=int(sys.argv[2]); T0=time.time()
m,g=pickle.load(open(f'{W}/w/map10.pkl','rb')); D,rows,single,T=pickle.load(open(f'{W}/w/map_dom.pkl','rb')); x0,added=pickle.load(open(f'{W}/w/map_dom_x.pkl','rb'))
n=len(g['c']); c=g['c']; I=g['I']
# 点 v の y (x_v <= y の行) と「連続列だけの or」の行
zone={}; ors=collections.defaultdict(list)
for v,L in single.items():
    for q in L:
        if len(q)==1 and I[next(iter(q))]: zone.setdefault(v,[]).append(next(iter(q)))
        elif v not in zone or True: ors[v].append(q)
V=[j for j in range(n) if not I[j]]; E=set()
# 1 列の行は and なので、点 v に入る辺は「一番大きい or の行」を使う (どの行でも正しい)。1 列だけの or (支配点) は辺として別に扱う
src=n; pr={}
for v in V:
    L=[q for q in ors.get(v,[])]
    if L: q=max(L,key=len); pr[v]=q
par=sp.coo_matrix((np.ones(sum(map(len,pr.values()))),([u for v in pr for u in pr[v]],[v for v in pr for u in pr[v]])),shape=(n,n)).tocsr()
nc,lab=connected_components(par,directed=False); print('成分',collections.Counter(lab[V]).most_common(3),'源',sum(v not in pr for v in V),'y を持つ点',len(zone),flush=True)
# 祖先の集合
def anc(d):
    S={d}; st=[d]
    while st:
        v=st.pop()
        for u in pr.get(v,()):
            if u not in S: S.add(u); st.append(u)
    return S
AN={d:sorted(anc(d)) for d in T}; print('祖先の大きさ',np.mean([len(a) for a in AN.values()]),round(time.time()-T0,1),flush=True)
SC=10**6
def mincut(d,cap):
    N=AN[d]; k=len(N); ix={v:i for i,v in enumerate(N)}; r=[];q=[];w=[]
    for v in N:
        i=ix[v]
        if v!=d: r.append(2*i);q.append(2*i+1);w.append(cap[v])
        P=pr.get(v)
        if P is None: r.append(2*k);q.append(2*i);w.append(100*SC)
        else:
            for u in P: r.append(2*ix[u]+1);q.append(2*i);w.append(100*SC)
    G=sp.csr_matrix((np.array(w,dtype=np.int32),(r,q)),shape=(2*k+1,2*k+1),dtype=np.int32)
    if d not in pr: return None
    f=maximum_flow(G,2*k,2*ix[d]); R=(G-f.flow).tocsr(); R.data[R.data<0]=0; R.eliminate_zeros()
    seen=np.zeros(2*k+1,bool); st=[2*k]; seen[2*k]=True
    while st:
        a=st.pop()
        for b in R.indices[R.indptr[a]:R.indptr[a+1]]:
            if not seen[b]: seen[b]=True; st.append(b)
    return f.flow_value/SC,[v for v in N if v!=d and seen[2*ix[v]] and not seen[2*ix[v]+1]]
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue('threads',1); q=dict(g); q['I']=np.zeros(n,bool); h.passModel(toh(q)); k=len(added); h.addRows(k,np.full(k,-INF),np.zeros(k),2*k,np.arange(0,2*k,2,dtype=np.int32),np.array(list(added),dtype=np.int32).ravel(),np.tile([1.,-1.],k)); h.run(); print('始め',h.getInfo().objective_function_value)
tot=0; allc=[]; rd=0
while time.time()-T0<TL:
    x=np.clip(np.array(h.getSolution().col_value),0,1); R=[]; rd+=1
    for d in T:
        if x[d]<1e-5 or time.time()-T0>TL: continue
        cap={v:int(x[v]*SC) for v in AN[d]}; zs=[]
        for it in range(6 if GR else 1):
            r=mincut(d,cap)
            if r is None: break
            val,C=r; by=collections.defaultdict(list)
            for v in C:
                if zone.get(v): by[min(zone[v],key=lambda z:x[z])].append(v)
            cand=[(sum(cap[v] for v in L)/SC-x[z],z) for z,L in by.items() if sum(cap[v] for v in L)/SC>x[z]+1e-6 and z not in zs] if GR else []
            if not cand: break
            z=max(cand)[1]; zs.append(z)
            for v in AN[d]:
                if z in zone.get(v,()): cap[v]=0
        if r is None: continue
        tz=set(zs); L=[z for z in zs if any(z in zone.get(v,()) for v in C)]; rest=[v for v in C if not any(z in tz for z in zone.get(v,()))]
        if x[d]>x[L].sum()+x[rest].sum()+1e-4: R.append([d]+sorted(set(L)|set(rest)))
    if not R: break
    nr=h.getNumRow(); st=np.cumsum([0]+[len(a) for a in R[:-1]]); ind=np.concatenate(R); val=np.concatenate([[1.]+[-1.]*(len(a)-1) for a in R]); h.addRows(len(R),np.full(len(R),-INF),np.zeros(len(R)),len(ind),st.astype(np.int32),ind.astype(np.int32),val); assert h.getNumRow()==nr+len(R); h.run(); tot+=len(R); allc+=R
    print(rd,len(R),'長さ',np.mean([len(a)-1 for a in R]).round(1),h.getInfo().objective_function_value,round(time.time()-T0,1),flush=True)
pickle.dump(allc,open(f'{W}/w/map_cuts{GR}.pkl','wb'))

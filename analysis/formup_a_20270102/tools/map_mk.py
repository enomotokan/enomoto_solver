"""map10: 支配点の式の MPS。dom = 一番近い支配点の式 x_v <= x_a を足す。rep = そのうえで、鎖 x_v <= x_a <= ... <= w で言える 2 列の行を外す。g = HiGHS の前処理だけ (対照)"""
from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/map10.pkl','rb')); D,rows,single,T=pickle.load(open(f'{W}/w/map_dom.pkl','rb')); n=len(g['c']); g=dict(g); t0=time.time()
by=collections.defaultdict(set)      # v -> 支配する列 (y も x も)
for a,S in D.items():
    for v in S: by[v].add(a)
# 互いに支配しあう (同値) 組は番号の小さい方を代表にして輪を避ける
eqv=sum(1 for v in by for a in by[v] if v in by.get(a,())); print('同値の対',eqv//2)
near={}
for v,S in by.items():
    S={a for a in S if not (v in by.get(a,()) and a>v)}
    near[v]={a for a in S if not any(b!=a and a in by.get(b,()) and not (b in by.get(a,()) and b>a) for b in S)}
two={(v,next(iter(q))) for v,L in single.items() for q in L if len(q)==1}
new=[(v,a) for v,S in near.items() for a in S if (v,a) not in two]; print('一番近い支配の式',sum(map(len,near.values())),'既にある',len(two),'足す',len(new),'秒',round(time.time()-t0,2))
def add(q,R):
    k=len(R); M=sp.csr_matrix((np.tile([1.,-1.],k),(np.repeat(range(k),2),np.array(R).ravel())),shape=(k,n)); return dict(q,A=sp.vstack([q['A'],M]).tocsc(),rl=np.r_[q['rl'],np.full(k,-INF)],ru=np.r_[q['ru'],np.zeros(k)],rn=q['rn']+[f'dom{i}' for i in range(k)])
dom=add(g,new); keep_edges={(v,a) for v,S in near.items() for a in S}
A=g['A'].tocsr(); drop=np.zeros(A.shape[0],bool)
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
    if len(J)!=2: continue
    if g['rl'][i]==0 and g['ru'][i]==INF: V=-V
    elif not(g['ru'][i]==0 and g['rl'][i]==-INF): continue
    if V[0]*V[1]<0 and abs(V[0]+V[1])<1e-12:
        v,a=(J[0],J[1]) if V[0]>0 else (J[1],J[0])
        if (int(v),int(a)) not in keep_edges: drop[i]=True
rep=dict(dom,A=dom['A'].tocsr()[np.r_[~drop,np.ones(len(new),bool)]].tocsc()); k=np.r_[~drop,np.ones(len(new),bool)]; rep['rl']=dom['rl'][k];rep['ru']=dom['ru'][k];rep['rn']=[r for r,a in zip(dom['rn'],k) if a]; print('外す 2 列の行',drop.sum())
x=np.load(f'{W}/w/map10.opt.npy'); N={c:j for j,c in enumerate(m['cn'])}; o=np.array([x[N[c]] for c in g['cn']])
for nm,q in (('g',g),('dom',dom),('rep',rep)):
    a=q['A']@o; print(nm,stat(q),'LP',lp(q)[:2],'最適解の破れ',max((q['rl']-a).max(),(a-q['ru']).max()),flush=True); write(q,f'{W}/w/map_{nm}.mps')

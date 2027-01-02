"""map10: 連続列 x (≤1) の「x_v <= Σ_{u∈P} x_u」(係数 1、右辺 0) と x <= y から、到達の点グラフを作り、
LP 解で点の切断 (容量 = x の値) を最大流で分離して x_d <= Σ_{切断} x を足す。支配点 (1 点の切断) だけの版と全部の版を比べる。
python3 map_dom.py dom|cut"""
from lib import *; import pickle,os,time,sys,warnings; warnings.filterwarnings('ignore')
W=os.environ['W']; mode=sys.argv[1]; T0=time.time()
m,g=pickle.load(open(f'{W}/w/map10.pkl','rb')); g=dict(g); A=g['A'].tocsr(); n=A.shape[1]; c=g['c']
# v <= Σ P: 1 列が負の側、ほかが正の側 (値を正規化)
pred={}; single=collections.defaultdict(list)
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e]; V=A.data[s:e]
    if g['ru'][i]==0 and g['rl'][i]==-INF: pass
    elif g['rl'][i]==0 and g['ru'][i]==INF: V=-V
    else: continue
    V=V/abs(V).max(); p=J[V>0]; q=J[V<0]
    if len(p)!=1 or not np.allclose(abs(V),1): continue
    single[int(p[0])].append(frozenset(map(int,q)))
print('x<=Σ の行',sum(map(len,single.values())),'1 列に複数',collections.Counter(len(v) for v in single.values()).most_common(5))
# 目的の列 (max Σ x → c<0)
T=[j for j in range(n) if c[j]<0]; print('目的の列',len(T),'2 択',g['I'].sum())
# and-or の構造: v の行が複数 = and。各行が or。切断の一般形は「v=1 なら、どの行でも q のどれかが 1」
# 固定点: 集合 S を 0 にしたとき 0 になる列 = probing の閉包。支配点: a を 0 にすると 0 になる列の全部
occ=collections.defaultdict(list); rows=[]
for v,L in single.items():
    for q in L: rows.append((v,len(q))); [occ[u].append(len(rows)-1) for u in q]
def closure(S):
    dead=set(S); st=list(S); cnt={}
    while st:
        u=st.pop()
        for r in occ[u]:
            v,k=rows[r]; cnt[r]=cnt.get(r,0)+1
            if cnt[r]==k and v not in dead: dead.add(v); st.append(v)
    return dead
t=time.time(); D={a:closure([a])-{a} for a in range(n)}; print('支配の対',sum(map(len,D.values())),'秒',round(time.time()-t,2)); pickle.dump((D,rows,dict(single),T),open(f'{W}/w/map_dom.pkl','wb'))
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue('threads',1); q=dict(g); q['I']=np.zeros(n,bool); h.passModel(toh(q)); h.run(); print('LP',h.getInfo().objective_function_value,flush=True)
by=collections.defaultdict(list)
for a,S in D.items():
    for v in S: by[v].append(a)
tot=0; added=set()
for rd in range(60):
    x=np.array(h.getSolution().col_value); R=[]
    for v,L in by.items():
        a=min(L,key=lambda a:x[a])
        if x[v]>x[a]+1e-6 and (v,a) not in added: R.append((v,a)); added.add((v,a))
    if not R: break
    k=len(R); tot+=k; h.addRows(k,np.full(k,-INF),np.zeros(k),2*k,np.arange(0,2*k,2,dtype=np.int32),np.array(R,dtype=np.int32).ravel(),np.tile([1.,-1.],k)); h.run()
    print(rd,k,h.getInfo().objective_function_value,round(time.time()-T0,1),flush=True)
    if time.time()-T0>85: break
x=np.array(h.getSolution().col_value); pickle.dump((x,added),open(f'{W}/w/map_dom_x.pkl','wb')); print('支配点の行',tot,'y の分数',sum((x[j]>1e-6)&(x[j]<1-1e-6) for j in np.where(g['I'])[0]),'x の和',-c@x)

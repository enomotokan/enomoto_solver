# cost266 の試し (名前を読む、1 問だけ): 連結な点の集合の切り口の段の凸包を分離。MODE=h|m|k、引数 点の数 辺の数 [f: 品種ごとの上限 (一般には正しくない、試しだけ)] [出力.mps]。作業所は環境変数 W
# cost266: 点の集合 S の切り口の整数包 (辺ごとに段を高々 1 つ選ぶ、容量の和 ≥ 需要) を分離して根の LP を見る
import sys,re,itertools,time,math,os; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'presgap_20270102/tools'))
from lib import *
m=read('' + os.environ.get('W', '.') + '/cost266-UUE.mps.gz'); A=m['A'].tocsr(); cn=m['cn']; rn=m['rn']; ix={k:i for i,k in enumerate(cn)}
# 辺の両端: 流れ EF(k__F Le) の符号から。行の名前 FC(k__Node)
ends={}; dem={}; nodes=set(); K=set()
for i,r in enumerate(rn):
    g=re.match(r'FC\((.*?)__(.*?)__(.*)\)$',r)
    if g:
        k,v=g.group(2),g.group(3); nodes.add(v); K.add(k); dem[k,v]=m['rl'][i]
        for j,a in zip(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]]):
            h=re.match(r'EF\(.*__([FB])L(\d+)\)$',cn[j])
            if h and h.group(1)=='F': ends.setdefault(int(h.group(2)),{}).setdefault(v,set()).add(a)
E={e:tuple(sorted(d)) for e,d in ends.items()}; nodes=sorted(nodes); U=[7560,30240,120960]
print('点',len(nodes),'辺',len(E),'品種',len(K),'端の数',set(len(x) for x in E.values()))
adj={v:set() for v in nodes}
for a in E.values():
    if len(a)==2: adj[a[0]].add(a[1]); adj[a[1]].add(a[0])
def D(S):  # 各品種で S の中の正味の需要の絶対値
    return sum(abs(sum(dem.get((k,v),0) for v in S)) for k in K)
xs={e:[ix[f'XHC(LD_LD_{u}.000000__L{e})'] for u in U] for e in E}; cst={e:[m['c'][j] for j in xs[e]] for e in E}
# 連結な S (大きさ sz まで) で切り口の辺が q 本以下
MODE=os.environ.get('MODE','h'); sz,q=int(sys.argv[1]),int(sys.argv[2]); fam=set()
fr={frozenset([v]) for v in nodes}
for s in range(sz):
    fam|=fr; fr={f|{w} for f in fr for v in f for w in adj[v]-f}
cut={}
for f in fam:
    d=tuple(sorted(e for e,a in E.items() if len(set(a)&f)==1))
    if len(d)<=q: cut[d]=max(cut.get(d,0),D(f))
print('切り口',len(cut))
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); mm=dict(m); mm['I']=np.zeros(len(m['c']),bool); h.passModel(toh(mm)); h.run(); print('LP',h.getInfo().objective_function_value)
if len(sys.argv)>3 and sys.argv[3]=='f':
    sup={k:max(dem.get((k,v),0) for v in nodes) for k in K}; fo=collections.defaultdict(list)
    for c,j in ix.items():
        g=re.match(r'EF\((.*?)__(.*?)__([FB])L(\d+)\)$',c)
        if g: fo[g.group(2),int(g.group(4))].append(j)
    for (k,e),L in fo.items():
        D0=sup[k]; h.addRow(-INF,0.,len(L)+3,np.array(L+xs[e],np.int32),np.array([1.]*len(L)+[-float(min(u,D0)) for u in U]))
    t0=time.time(); h.run(); print('品種ごとの上限',len(fo),h.getInfo().objective_function_value,round(time.time()-t0,1),sorted(sup.values())[::6])
cap=np.array([0]+U,float)
# 面の分離: 各切り口の点の凸包から一番離す (係数 ≥ 0、右辺 1 に正規化: a·x ≥ 1, 全部の極小点で ≥ 1)
mins={}
def minimal(k,dm):
    P=[]
    for c in itertools.product(range(4),repeat=k):
        t=sum(cap[i] for i in c)
        if t>=dm and all(ci==0 or t-cap[ci]+cap[ci-1]<dm for ci in c): P.append(c)
    return P
T=time.time(); 
for it in range(30):
    x=np.array(h.getSolution().col_value); new=0
    for d,dm in cut.items():
        k=len(d)
        if MODE in 'mk':
            z=np.array([x[j] for e in d for j in xs[e]]); u=np.array(U*k,float); J=[j for e in d for j in xs[e]]; best=(1e-4,None)
            for dl in ([0]+U if MODE=='m' else [0]):
                if dl==0: w_=np.minimum(u,dm)/dm; b_=1.
                else:
                    r=dm/dl-math.floor(dm/dl); 
                    if r<1e-9: r=1.
                    w_=np.floor(u/dl+1e-9); fr_=u/dl-w_; w_=w_+np.minimum(1,fr_/r); b_=math.ceil(dm/dl-1e-9); w_,b_=w_/b_,1.
                v_=b_-w_@z
                if v_>best[0]: best=(v_,w_)
            if best[1] is not None: h.addRow(1.-1e-9,INF,len(J),np.array(J,np.int32),best[1]); new+=1
            continue
        if d not in mins:
            P=minimal(k,dm); M=np.zeros((len(P),3*k))
            for r,c in enumerate(P):
                for i,ci in enumerate(c):
                    if ci: M[r,3*i+ci-1]=1
            mins[d]=M
        M=mins[d]; z=np.array([x[j] for e in d for j in xs[e]])
        if M.shape[0]==0: print('不能',d,dm); continue
        # min a·z s.t. M a ≥ 1, 単調 a (段が大きいほど大きい), a≥0  (極小点より上の点も満たすよう単調にする)
        from scipy.optimize import linprog
        G=[]; 
        for i in range(k):
            for b in (0,1): g=np.zeros(3*k); g[3*i+b]=1; g[3*i+b+1]=-1; G.append(g)
        r=linprog(z,A_ub=np.vstack([-M,G]),b_ub=np.r_[-np.ones(len(M)),np.zeros(len(G))],bounds=(0,1),method='highs')
        if r.status==0 and r.fun<1-1e-4:
            a=r.x; nz=[i for i in range(3*k) if a[i]>1e-9]; h.addRow(1.-1e-9,INF,len(nz),np.array([[j for e in d for j in xs[e]][i] for i in nz],np.int32),a[nz]); new+=1
    h.run(); print(it,new,round(h.getInfo().objective_function_value),round(time.time()-T,1),flush=True)
    if not new or time.time()-T>60: break

if len(sys.argv)>4:
    r0=A.shape[0]; l=h.getLp(); rv=np.array(h.getSolution().row_value); rl=np.array(l.row_lower_); ru=np.array(l.row_upper_)
    keep=[i for i in range(r0,l.num_row_) if min(rv[i]-rl[i],ru[i]-rv[i])<=1e-6*(1+abs(rv[i])) or (ru[i]==0 and 0)]
    f=froml(l)['A'].tocsr(); w=dict(m); w['A']=sp.vstack([A,f[keep]]).tocsc(); w['rl']=np.r_[m['rl'],rl[keep]]; w['ru']=np.r_[m['ru'],ru[keep]]; w['rn']=list(m['rn'])+[f'zc{i}' for i in range(len(keep))]
    import gzip
    x=np.zeros(len(ix))
    for t in gzip.open('' + os.environ.get('W', '.') + '/cost266-UUE.sol.gz','rt'):
        t=t.split()
        if len(t)>1 and t[0] in ix: x[ix[t[0]]]=float(t[1])
    v=f[keep]@x; print('足した行',len(keep),'全部',l.num_row_-r0,'公開の解の破れ',max(0,(rl[keep]-v).max(),(v-ru[keep]).max()),'LP',lp(w)[0]); write(w,sys.argv[4])

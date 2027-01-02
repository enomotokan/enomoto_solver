"""nexp: 点の組 S の部分問題の行。S の中の点の需要の行と、S の点に入る枝だけの小さい MIP の最適値 z(S) → Σ_{S に触る枝} 費用 x >= z(S)。python3 nexp_sub.py 秒 最大の組"""
from lib import *; import pickle,os,sys,time
W=os.environ['W']; TL=float(sys.argv[1]); KM=int(sys.argv[2]); m,g=pickle.load(open(f'{W}/w/nexp-150-20-8-5.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); c=m['c']; n=len(c); T0=time.time()
ys={}; cap={}
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
    if m['rn'][i].startswith('AVUB'): y=[j for j in J if N[j][0]=='y'][0]; ys[y]=[(j,-v) for j,v in zip(J,V) if j!=y]
head={};tail={};dem={}
for i in range(A.shape[0]):
    if m['rn'][i].startswith('DEM'):
        J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
        up=m['rl'][i]==-INF   # 供給の点は「<= -22」= 出る - 入る ... 入る - 出る <= ではなく自由に出せる上限かを符号で見る
        for j,v in zip(J,V): (head if v>0 else tail)[j]=i
        dem[i]=(m['rl'][i],m['ru'][i])
print('両端のある枝',sum(j in head and j in tail for j in ys),'需要の点',sum(a>0 for a,_ in dem.values()),'供給',sum(b<0 for _,b in dem.values()))
inn=collections.defaultdict(list)
out=collections.defaultdict(list)
for j,i in head.items(): inn[i].append(j)
for j,i in tail.items(): out[i].append(j)
memo={}; esc={}
def z(S):
    if S in memo: return memo[S]
    Y=sorted({y for v in S for y in inn[v]+out[v]}); sup=lambda v:dem[v][0]==-INF; F0={y for y in Y if (tail[y] in S and head[y] not in S and not sup(tail[y])) or (head[y] in S and tail[y] not in S and sup(head[y]))}; ix={}; R=[];C=[];V=[];lo=[];hi=[];k=0;cc=[];I=[];ub=[]
    # 外から入る枝は点ごとに同じ費用の段をまとめず、そのまま入れる
    for y in Y:
        ix[y]=len(cc);cc.append(0.);I.append(False);ub.append(INF)
        for x,a in ys[y]: ix[x]=len(cc);cc.append(0. if y in F0 else c[x]);I.append(True);ub.append(1.)
        R.append(k);C.append(ix[y]);V.append(1.)
        for x,a in ys[y]: R.append(k);C.append(ix[x]);V.append(-a)
        lo.append(-INF);hi.append(0.);k+=1
        for x,_ in ys[y]: R.append(k);C.append(ix[x]);V.append(1.)
        lo.append(-INF);hi.append(1.);k+=1
    for v in S:
        for y in inn[v]: R.append(k);C.append(ix[y]);V.append(1.)
        for y in out[v]:
            R.append(k);C.append(ix[y]);V.append(-1.)
        lo.append(dem[v][0]);hi.append(dem[v][1]);k+=1   # 入る - 中へ出る >= 需要 (外へ出る分は 0 以上なので落とすと緩む)
    q=dict(A=sp.csc_matrix((V,(R,C)),shape=(k,len(cc))),c=np.array(cc),lb=np.zeros(len(cc)),ub=np.array(ub),rl=np.array(lo),ru=np.array(hi),I=np.array(I)); h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',2.); h.setOptionValue('mip_rel_gap',0.); h.passModel(toh(q)); h.run(); v_=np.array(h.getSolution().col_value); memo[S]=(np.ceil(h.getInfo().mip_dual_bound-1e-6),[x for y in Y if y not in F0 for x,_ in ys[y]]); esc[S]=[a for y in Y if y not in F0 for a in (tail[y],head[y]) if a not in S and len(v_) and v_[ix[y]]>1e-6]; return memo[S]
xo=np.load(f'{W}/w/nexp-150-20-8-5.opt.npy')
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); q=dict(m,I=np.zeros(n,bool)); h.passModel(toh(q)); h.run(); cuts=set()
def addc(L):
    st=[0];ind=[];val=[];lo=[]
    for S in L: v,X=memo[S]; ind+=X; val+=[c[x] for x in X]; st.append(len(ind)); lo.append(v); assert c[X]@xo[X]>=v-1e-6,(S,v)
    h.addRows(len(L),np.array(lo,float),np.full(len(L),INF),len(ind),np.array(st[:-1],dtype=np.int32),np.array(ind,dtype=np.int32),np.array(val)); cuts.update(L); h.run()
D=[v for v,(a,b) in dem.items() if a>0 or b<0]; L=[frozenset([v]) for v in D]; [z(S) for S in L]; addc(L); print('1 点ずつ',len(L),'和',sum(memo[S][0] for S in L),'LP',h.getInfo().objective_function_value,round(time.time()-T0,1),flush=True)
rd=0
def Yset(a,F): return [y for y in inn[a] if tail[y] in F]+[y for y in out[a] if head[y] in F]
while time.time()-T0<TL:
    x=np.array(h.getSolution().col_value); rd+=1; w=collections.Counter()
    for y in ys:
        if y in head and y in tail: w[tail[y],head[y]]+=x[y]
    L=[]
    for v in D:
        F=frozenset([v]); z(F)
        while len(F)<KM and time.time()-T0<TL:
            # 抜け道 (部分問題の解が外からもらった先のうち、供給でない点) を足す。なければ LP の流れの多い入り口の点
            e=esc[F]
            if not e: break
            e=sorted(set(e),key=lambda a:-sum(x[y] for y in Yset(a,F)))[:1]; F=F|set(e)
            if F in cuts: continue
            val,X=z(F)
            if c[X]@x[X]<val-1e-3: L.append(F); break
    L=list(set(L))
    if not L: print('見つからない'); break
    addc(L); print(rd,len(L),'組の大きさ',collections.Counter(map(len,L)),'LP',round(h.getInfo().objective_function_value,3),round(time.time()-T0,1),flush=True)
pickle.dump([(memo[S][0],memo[S][1]) for S in cuts],open(f'{W}/w/nexp_cuts.pkl','wb'))

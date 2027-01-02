"""LP の半整数の解を衝突の表の上で切る一般形の数え: python odd.py <MPS> → 1 行の JSON。
問題 (当方の前処理の後) の LP の解で、(C) クリークを衝突の表で広げた行、(O) 奇閉路 Σ x <= (k-1)/2 (最短路で作る。輪の外の列の持ち上げはしない) を、
破れがなくなるか秒が切れるまで足し、LP の伸びを見る。衝突は行のクリーク (onemerge.cliques、つり合いの行ごしの写しを含む) だけ。"""
import sys,json,os,time,heapq
sys.path.insert(0,'/home/user/enomoto_solver/analysis/presgap_20270102/tools')
from onemerge import *
p=os.path.basename(sys.argv[1]).split('.mps')[0]; T=float(sys.argv[2]) if len(sys.argv)>2 else 25.; r=dict(p=p)
m=read(sys.argv[1]); t0=time.time(); cl,eq,mem=cliques(m,tl=8); B=m['I']&(m['lb']==0)&(m['ub']==1); r['ncl']=len(cl); r['tc']=round(time.time()-t0,2)
q=dict(m); q['I']=np.zeros(len(m['c']),bool); h=highspy.Highs()
for k,v in dict(output_flag=False,threads=1,time_limit=40.).items(): h.setOptionValue(k,v)
h.passModel(toh(q)); h.run(); ok=lambda: h.getModelStatus()==highspy.HighsModelStatus.kOptimal
def out(): print(json.dumps(r,default=float)); sys.exit()
if not ok(): r['lp0']=None; out()
r['lp0']=h.getInfo().objective_function_value; r['tlp']=round(time.time()-t0-r['tc'],2)
def sep(x):
    v=lambda f: 1-x[f>>1] if f&1 else x[f>>1]
    F=[f for j in np.where(B&(x>1e-6)&(x<1-1e-6))[0] for f in (2*int(j),2*int(j)+1) if f in mem]; S=set(F)
    adj=collections.defaultdict(set)
    for k in {k for f in F for k in mem[f]}:
        K=[f for f in cl[k] if f in S]
        if 1<len(K)<=300:
            for f in K: adj[f].update(K)
    for f in F: adj[f].discard(f); adj[f].add(f^1)
    C={};O={}
    for f in sorted(F,key=lambda f:-v(f))[:400]:      # 貪欲なクリーク
        K=[f]; A=set(adj[f])
        while A:
            g=max(A,key=lambda g:(v(g),-g)); K.append(g); A&=adj[g]
        if sum(map(v,K))>1+1e-4: C[frozenset(K)]=1
    for s in sorted(F,key=lambda f:abs(v(f)-.5))[:150]:  # 2 部に分けた写しの最短路。辺の重み 1-x_a-x_b
        D={(s,0):0.}; P={}; Q=[(0.,s,0)]
        while Q:
            d,a,b=heapq.heappop(Q)
            if d>D[a,b]+1e-12: continue
            if d>=1-1e-4 or (a,b)==(s,1): break
            for g in adj[a]:
                e=d+max(0.,1-v(a)-v(g))
                if e<D.get((g,1-b),1-1e-4)-1e-12: D[g,1-b]=e; P[g,1-b]=(a,b); heapq.heappush(Q,(e,g,1-b))
        if (s,1) in P:
            w=[];c=(s,1)
            while c!=(s,0): c=P[c]; w.append(c[0])
            if len(w)>3 and len(set(w))==len(w) and len({f>>1 for f in w})==len(w): O[frozenset(w)]=(len(w)-1)//2
        if time.time()-t0>T+10: break
    return C,O
def run(use):
    h.passModel(toh(q)); h.run(); n=[0,0]; rd=0; ts=time.time(); z=r['lp0']; done=False
    while time.time()-ts<T and ok():
        z=h.getInfo().objective_function_value; x=np.array(h.getSolution().col_value); C,O=sep(x); R=(list(C.items()) if 'C' in use else [])+(list(O.items()) if 'O' in use else [])
        if not R: done=True; break
        n[0]+=len(C) if 'C' in use else 0; n[1]+=len(O) if 'O' in use else 0; rd+=1
        for K,b in R: L=sorted(K); h.addRow(-INF,float(b-sum(f&1 for f in L)),len(L),np.array([f>>1 for f in L],np.int32),np.array([-1. if f&1 else 1. for f in L]))
        h.run()
    return dict(lp=z,n=n,rd=rd,done=done,t=round(time.time()-ts,1))
r['C']=run('C'); r['CO']=run('CO') ; out()

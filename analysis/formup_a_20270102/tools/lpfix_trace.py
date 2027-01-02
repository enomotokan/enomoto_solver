"""手 B の試しを止めずに全部回し、列・深さごとの手間と当たりを記録する: python3 lpfix_trace.py 問題 秒 [前処理 0/1] → $W/w/tr_問題.json
手間の単位は (反復 + 行の数の 1 割) × 非零。根の LP の手間も同じ単位で測る (止める線の物差し)。組 = 目的の向き・出る行の (長さ・型・係数) の並びが同じ列"""
from lib import *; import os,sys,json,time
W=os.environ['W']; p=sys.argv[1]; TL=float(sys.argv[2]); m=read(f'{W}/all/{p}.mps.gz')
if len(sys.argv)<4 or int(sys.argv[3]): m=hpre(m,time_limit=60.)
s=1. if m['sense']==highspy.ObjSense.kMinimize else -1.; A=m['A'].tocsr(); A.sum_duplicates(); C=m['A'].tocsc(); lb,ub,I,c=m['lb'],m['ub'],m['I'],m['c']*s; rl=np.diff(A.indptr); NZ=20000
def solve(q,tl=60.):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',tl); h.passModel(toh(q)); h.run(); i=max(0,h.getInfo().simplex_iteration_count); return h,(i+.1*q['A'].shape[0])*q['A'].nnz
h,w0=solve(dict(m,I=np.zeros(len(c),bool))); x=np.array(h.getSolution().col_value); ok=h.getModelStatus()==highspy.HighsModelStatus.kOptimal
Q=[j for j in np.where(c!=0)[0] if I[j] and lb[j]==0 and ub[j]==1]; sig={}; T=[]; t0=time.time()
ty=np.where(m['rl']==m['ru'],0,np.where(m['rl']==-INF,1,2))
for a,j in enumerate(Q):
    R=C.indices[C.indptr[j]:C.indptr[j+1]]; V=C.data[C.indptr[j]:C.indptr[j+1]]; k=(c[j]>0,tuple(sorted((int(rl[i]),int(ty[i]),int(np.sign(v))) for i,v in zip(R,V)))); g=sig.setdefault(k,len(sig))
    if time.time()-t0>TL: continue
    v=1. if c[j]<0 else 0.; cols={j}; rows=[]; rs=set(); front=[j]; L=[]
    for d in range(6):
        new=sorted({i for k in front for i in C.indices[C.indptr[k]:C.indptr[k+1]]}-rs); z=int(rl[new].sum())
        if not new: break
        if rl[rows].sum()+z>NZ and d>0:
            o=sorted(new,key=lambda i:(sum(k not in cols for k in A.indices[A.indptr[i]:A.indptr[i+1]])/rl[i],rl[i])); b=NZ-rl[rows].sum(); new=[]
            for i in o:
                if rl[i]<=b: new.append(i); b-=rl[i]
            if not new: break
        rs|=set(new); rows+=new; nc=sorted({k for i in new for k in A.indices[A.indptr[i]:A.indptr[i+1]]}-cols); cols|=set(nc); front=nc
        if d<1: continue
        K=np.array(sorted(cols)); S=A[rows][:,K]; l=lb[K].copy();u=ub[K].copy(); q=np.searchsorted(K,j); l[q]=u[q]=v
        h,w=solve(dict(A=S.tocsc(),c=np.zeros(len(K)),lb=l,ub=u,rl=m['rl'][rows],ru=m['ru'][rows],I=np.zeros(len(K),bool)),10.); hit=h.getModelStatus()==highspy.HighsModelStatus.kInfeasible; L.append((d+1,float(w),bool(hit)))
        if hit or rl[rows].sum()>=NZ*.9: break
    T.append(dict(j=int(j),g=g,c=float(abs(c[j])),x=float(abs(x[j]-v)) if ok else None,L=L))   # x = 根の LP が良い側からどれだけ離れているか
json.dump(dict(p=p,root=float(w0),ok=ok,n=len(Q),T=T),open(f'{W}/w/tr_{p}.json','w')); print(p,'列',len(Q),'見た',len(T),'組',len(sig),'固定',sum(bool(t['L'] and t['L'][-1][2]) for t in T),'手間/根の LP',round(sum(w for t in T for _,w,_ in t['L'])/w0,2),'秒',round(time.time()-t0,1),flush=True)

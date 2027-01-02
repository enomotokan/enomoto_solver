"""近くの行だけの LP での試し固定 (問題名によらない)。目的にある 0-1 列 x を「目的に良い側」の値に置き、x から行→列→行…と広げた小さい LP が実行不能なら反対側に固定する。
行を落とした緩和で実行不能なら元でも実行不能なので、解を 1 つも失わない。広げ方: 深さ 1,2,3… と行を増やし、実行不能が出るか、列の数が上限を越えたら止める。
python3 lpfix.py 元.mps[.gz] 出力.mps|- 1本の非零の上限 秒 [深さの上限]"""
from lib import *; import sys,time
def main(f,out,NZ,TL,RD=6,verbose=1,pre=0):
    m=read(f)
    if pre: m=hpre(m,time_limit=60.)
    s=1. if m['sense']==highspy.ObjSense.kMinimize else -1.; A=m['A'].tocsr(); A.sum_duplicates(); C=m['A'].tocsc(); lb,ub,I,c=m['lb'],m['ub'],m['I'],m['c']*s
    Q=[j for j in np.where(c!=0)[0] if I[j] and lb[j]==0 and ub[j]==1]; t0=time.time(); fix={}; why=collections.Counter(); its=0; rl=np.diff(A.indptr); nzs=0
    for a,j in enumerate(Q):
        if time.time()-t0>TL: why['打ち切り']+=len(Q)-a; break
        v=1. if c[j]<0 else 0.; cols={j}; rows=[]; rs=set(); front=[j]; done='上限'
        for d in range(RD):
            new=sorted({i for k in front for i in C.indices[C.indptr[k]:C.indptr[k+1]]}-rs); z=int(rl[new].sum())
            if not new: done='全部見た'; break
            if rl[rows].sum()+z>NZ and d>0:   # 1 段まるごと入らないときは、すでに入った列に多く触る行 (新しい列の割合が少ない行) から入れる
                o=sorted(new,key=lambda i:(sum(k not in cols for k in A.indices[A.indptr[i]:A.indptr[i+1]])/rl[i],rl[i])); b=NZ-rl[rows].sum(); new=[]
                for i in o:
                    if rl[i]<=b: new.append(i); b-=rl[i]
                if not new: break
            rs|=set(new); rows+=new; nc=sorted({k for i in new for k in A.indices[A.indptr[i]:A.indptr[i+1]]}-cols); cols|=set(nc); front=nc
            if d<1: continue
            K=np.array(sorted(cols)); S=A[rows][:,K]; l=lb[K].copy();u=ub[K].copy(); p=np.searchsorted(K,j); l[p]=u[p]=v
            h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',10.); h.passModel(toh(dict(A=S.tocsc(),c=np.zeros(len(K)),lb=l,ub=u,rl=m['rl'][rows],ru=m['ru'][rows],I=np.zeros(len(K),bool)))); h.run(); nzs+=S.nnz; its+=max(0,h.getInfo().simplex_iteration_count)
            if h.getModelStatus()==highspy.HighsModelStatus.kInfeasible: fix[j]=1.-v; done=f'固定 深さ{d+1}'; break
            if rl[rows].sum()>=NZ*.9: break
        why[done]+=1
    el=time.time()-t0; lo=lb.copy(); up=ub.copy()
    for j,v in fix.items(): lo[j]=up[j]=v
    if verbose: print(f.split('/')[-1],'目的の 0-1',len(Q),'固定',len(fix),dict(why),'秒',round(el,1),'反復',its,'目的の自明な下界 前→後',sum(min(c[k]*lb[k],c[k]*ub[k]) for k in np.where(c)[0]),sum(min(c[k]*lo[k],c[k]*up[k]) for k in np.where(c)[0]),flush=True)
    if out!='-': write(dict(m,lb=lo,ub=up),out)
    return m,fix,el
if __name__=='__main__': main(sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4]),*map(int,sys.argv[5:6]))

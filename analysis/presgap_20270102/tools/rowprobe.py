"""行の試し固定: python rowprobe.py <前処理の後の MPS> [秒] [出す MPS]。「高々 1 つ」の行 Σ x <= 1 を、長い順に「全部 0」と仮定して行の伝播だけを飽きるまで回し、矛盾すれば Σ x = 1 に締める (見つけた分は次の試しに使う)。
数えの列 y = Σ x を前処理で消した後は、y を試し固定できないので、その代わり"""
import sys,os,time,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from lib import *
class Prop:
    def __init__(s,m):
        A=m['A'].tocsr(); s.A=A; s.At=m['A'].tocsc(); s.rl,s.ru=m['rl'].copy(),m['ru'].copy(); s.l,s.u=m['lb'].copy(),m['ub'].copy(); s.I=m['I']; s.base=s.run(s.l,s.u,None)
        if s.base is not None: s.l,s.u=s.base
    def run(s,l,u,rows,cap=3000000):
        """rows = 始めに見る行 (None は全部)。矛盾なら None。動いた列のある行だけを次の周に"""
        A=s.A; l,u=l.copy(),u.copy(); rows=np.arange(A.shape[0]) if rows is None else rows; w=0
        while len(rows):
            n=A.indptr[rows+1]-A.indptr[rows]; k=np.repeat(A.indptr[rows]-np.r_[0,np.cumsum(n)[:-1]],n)+np.arange(n.sum()); R=np.repeat(np.arange(len(rows)),n); J=A.indices[k]; V=A.data[k]; w+=len(k)
            if w>cap: break
            p=V>0; a=np.where(p,V*l[J],V*u[J]); b=np.where(p,V*u[J],V*l[J]); ia=np.isinf(a); ib=np.isinf(b); z=len(rows)
            mn=np.bincount(R,np.where(ia,0,a),z); mx=np.bincount(R,np.where(ib,0,b),z); na=np.bincount(R,ia,z); nb=np.bincount(R,ib,z); ru,rl=s.ru[rows],s.rl[rows]; t=1e-6*(1+np.minimum(np.abs(np.where(np.isinf(ru),0,ru)),1e6))
            if (((na==0)&(mn>ru+t))|((nb==0)&(mx<rl-t))).any(): return None
            rn=np.where(na[R]-ia==0,mn[R]-np.where(ia,0,a),-INF); rx=np.where(nb[R]-ib==0,mx[R]-np.where(ib,0,b),INF)
            with np.errstate(invalid='ignore'): x=(ru[R]-rn)/V; y=(rl[R]-rx)/V
            hi=np.where(p,x,y); lo=np.where(p,y,x); i=s.I[J]; hi=np.where(i,np.floor(hi+1e-6),hi); lo=np.where(i,np.ceil(lo-1e-6),lo)
            u2=u.copy(); l2=l.copy(); np.minimum.at(u2,J,hi); np.maximum.at(l2,J,lo)
            if (l2>u2+1e-6).any(): return None
            ch=np.where(np.where(s.I,(l2>l+.5)|(u2<u-.5),(l2>l+1e-3*np.maximum(1,np.abs(np.where(np.isinf(l),0,l))))|(u2<u-1e-3*np.maximum(1,np.abs(np.where(np.isinf(u),0,u))))|(np.isinf(u)&~np.isinf(u2))|(np.isinf(l)&~np.isinf(l2))))[0]; l,u=l2,u2
            if not len(ch): break
            c=s.At; rows=np.unique(np.concatenate([c.indices[c.indptr[j]:c.indptr[j+1]] for j in ch]))
        return l,u
def rowprobe(m,tl):
    """戻り値: 締めた行、見た行、候補の行、秒"""
    t0=time.time(); P=Prop(m); A=P.A; B=m['I']&(m['lb']>=0)&(m['ub']<=1); at=P.At; C=[]
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if len(J)>1 and m['ru'][i]==1 and m['rl'][i]<1 and (V==1).all() and B[J].all(): C.append((-len(J),i))
    C.sort(); hit=[]; seen=0
    for _,i in C:
        if time.time()-t0>tl: break
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; J=J[P.u[J]>.5]
        if (P.l[J]>.5).any(): continue
        seen+=1; u=P.u.copy(); u[J]=0; rows=np.unique(np.concatenate([at.indices[at.indptr[j]:at.indptr[j+1]] for j in J])) if len(J) else np.array([],int)
        if P.run(P.l,u,rows) is None: hit.append(int(i)); P.rl[i]=1.
    return hit,seen,len(C),time.time()-t0,P
if __name__=='__main__':
    m=read(sys.argv[1]); tl=float(sys.argv[2]) if len(sys.argv)>2 else 30.; h,s,c,t,P=rowprobe(m,tl); q=dict(m,cn=None,rn=None); q['rl']=P.rl
    L=np.diff(P.A.indptr); a=lp(m,tl=60); b=lp(q,tl=60) if h else a; print(json.dumps(dict(p=os.path.basename(sys.argv[1]),size=list(m['A'].shape),cand=c,seen=s,hit=len(h),len=[int(L[i]) for i in h[:20]],t=round(t,2),lp=[a[0],b[0]],st=[a[1],b[1]])),flush=True)
    if len(sys.argv)>3: q['rn']=[f'R{i}' for i in range(len(q['rl']))]; write(q,sys.argv[3])

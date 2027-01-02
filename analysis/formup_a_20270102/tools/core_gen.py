"""芯の緩和の一般形の数え。外す列の組 S を 3 通りに作る:
 g0 = 費用 0 の整数列の全部、g1 = 費用 0 の列の全部、g2 = 費用 0 の列を「同じ行に出る」でつないだ塊のうち、塊の行の根の LP の双対が全部 0 のもの (外しても根の LP の値は変わらない)。
S を含む行を落とした芯を解き、残した整数を固定して埋め直す。埋まらなければ、破れの和の双対の式 (LP で埋まらない時) か no-good (0-1 だけの時) を芯に足して続ける。
python3 core_gen.py 段 問題 [秒]: 段 1 = 大きさだけ → cg1.jsonl、段 2 = 解く (形ごと) → cg2.jsonl"""
from lib import *; from core_drop import drop; import os,sys,json,time
from scipy.sparse.csgraph import connected_components
W=os.environ['W']
def load(p):
    m=read(f'{W}/all/{p}.mps.gz')
    if m['sense']!=highspy.ObjSense.kMinimize: m['c']=-m['c'];m['off']=-m['off'];m['sense']=highspy.ObjSense.kMinimize
    return hpre(m,time_limit=60.)
def sets(g,y,tol=1e-9):
    Z=g['c']==0; R=dict(g0=Z&g['I'],g1=Z); A=abs(g['A'].tocsr()); J=np.where(Z)[0]
    B=(A[:,J]!=0).astype(float); n,lab=connected_components(sp.bmat([[None,B],[B.T,None]]),directed=False) if len(J) else (0,np.zeros(0,int)); lr,lc=lab[:A.shape[0]],lab[A.shape[0]:]
    bad=np.zeros(n,bool); t=np.diff(B.tocsr().indptr)>0; bad[lr[t&(abs(y)>tol)]]=True; s=np.zeros(len(Z),bool); s[J[~bad[lc]]]=True; R['g2']=s; nb=len(set(lc.tolist())); return R,nb,int(len(set(lc[~bad[lc]].tolist())))
def run(z,tl):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',max(tl,1.)); h.passModel(toh(z)); h.run(); i=h.getInfo(); return h.modelStatusToString(h.getModelStatus()),i.objective_function_value,np.array(h.getSolution().col_value),i.mip_dual_bound
def loop(g,S,TL):
    q,S,hit=drop(g,S); k=np.where(~S)[0]; K=[j for j in k if g['I'][j]]; pos={j:i for i,j in enumerate(k)}; M,n=g['A'].shape; E=sp.identity(M,format='csc'); T=time.time(); nf=ng=0; first=None; best=None; tc=0; tf=[]
    el=dict(g,A=sp.hstack([g['A'],E,-E]).tocsc(),c=np.r_[np.zeros(n),np.ones(2*M)],off=0.,lb=np.r_[g['lb'],np.zeros(2*M)],ub=np.r_[g['ub'],np.full(2*M,INF)],I=np.zeros(n+2*M,bool),cn=[f'c{i}' for i in range(n+2*M)]); bd=-INF; st='時間切れ'; B01=all(g['lb'][j]==0 and g['ub'][j]==1 for j in K)
    while time.time()-T<TL:
        t=time.time(); a=run(q,TL-(t-T)); tc+=time.time()-t; bd=max(bd,a[3]) if abs(a[3])<1e20 else bd
        if first is None: first=(a[0],a[1],a[3],round(tc,1))
        if a[0]!='Optimal' and not(len(a[2]) and abs(a[1])<1e20): st='芯 '+a[0]; break
        x=np.zeros(n); x[k]=a[2]; z=dict(el,lb=el['lb'].copy(),ub=el['ub'].copy())
        for j in K: z['lb'][j]=z['ub'][j]=round(x[j])
        t=time.time(); v=lp(z,tl=30.)
        if v[1]!='Optimal': st='弾性 LP '+v[1]; break
        if v[0]>1e-6: nf+=1; row=v[3][K]; rhs=float(row@np.round(x[K]))-v[0]
        else:
            y=dict(g,lb=g['lb'].copy(),ub=g['ub'].copy())
            for j in K: y['lb'][j]=y['ub'][j]=round(x[j])
            b=run(y,15.)
            if len(b[2]) and abs(b[1])<1e20: best=b[1]
            if b[0]!='Infeasible': st='埋め直し '+b[0]; tf.append(round(time.time()-t,2)); break
            if not B01: st='no-good 不可'; break
            ng+=1; row=np.array([1. if round(x[j]) else -1. for j in K]); rhs=float(sum(round(x[j]) for j in K)-1)
        tf.append(round(time.time()-t,2)); w=np.zeros(len(k)); w[[pos[j] for j in K]]=row; q=dict(q,A=sp.vstack([q['A'],sp.csr_matrix(w)]).tocsc(),rl=np.r_[q['rl'],-INF],ru=np.r_[q['ru'],rhs],rn=q['rn']+[f'cc{nf+ng}'])
    return dict(first=first,bd=bd,best=best,nf=nf,ng=ng,st=st,sec=round(time.time()-T,1),tfill=round(sum(tf),1))
if __name__=='__main__':
    p=sys.argv[2]; out=f'{W}/w/cg{sys.argv[1]}.jsonl'; g=load(p); r=dict(p=p)
    if g['A'].shape[0]:
        a=lp(g,tl=60.); r.update(lp0=a[0] if a[1]=='Optimal' else None,m=g['A'].shape[0],nI=int(g['I'].sum()),n=len(g['c']),nnz=int(g['A'].nnz))
        if a[1]=='Optimal' and len(a[4])!=r['m']: a=lp(g,solver='simplex',tl=60.,pre='off')
        if a[1]=='Optimal' and len(a[4])==r['m']:
            R,nb,nd=sets(g,a[4]); r.update(nb=nb,nd=nd)
            done={}
            for k,S in R.items():
                q,_,hit=drop(g,S) if S.any() else (None,None,np.zeros(1,bool)); D=dict(S=int(S.sum()),SI=int((S&g['I']).sum()),H=int(hit.sum()),nz=int(q['A'].nnz) if q else r['nnz'],left=int(q['I'].sum()) if q else r['nI'],cost=bool(q is not None and (q['c']!=0).any()))
                if sys.argv[1]=='2' and k in sys.argv[4].split(',') and S.any() and D['left'] and D['cost'] and not hit.all(): o=next((o for o in done if (done[o]==S).all()),None); D.update(dict(same=o) if o else loop(g,S,float(sys.argv[3]))); done.setdefault(k,S)
                r[k]=D
    open(out,'a').write(json.dumps(r)+'\n'); print(json.dumps(r)[:600],flush=True)

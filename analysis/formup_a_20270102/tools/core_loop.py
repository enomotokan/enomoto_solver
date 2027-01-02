"""芯の緩和のやり直し: 芯を解く → 残した整数を固定して元の LP の破れの和 v(x) を最小化 → v > 0 なら v* + d·(x − x*) <= 0 (d は固定した列の被約費用) を芯に足す。v = 0 なら残りを MIP で埋め、だめなら 0-1 の no-good。
python3 core_loop.py 問題 全体の秒 (HiGHS 1T、前処理の後)"""
from lib import *; from core_drop import drop; import os,sys,time
W=os.environ['W']; p,TL=sys.argv[1],float(sys.argv[2]); m=read(f'{W}/all/{p}.mps.gz')
if m['sense']!=highspy.ObjSense.kMinimize: m['c']=-m['c'];m['off']=-m['off'];m['sense']=highspy.ObjSense.kMinimize
g=hpre(m); q,S,hit=drop(g,g['I']&(g['c']==0)); k=np.where(~S)[0]; pos={j:i for i,j in enumerate(k)}; K=[j for j in k if g['I'][j]]; M=g['A'].shape[0]; n=len(g['c'])
def run(z,tl):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',max(tl,1.)); h.passModel(toh(z)); h.run(); i=h.getInfo(); return h.modelStatusToString(h.getModelStatus()),i.objective_function_value,np.array(h.getSolution().col_value),i.mip_dual_bound
E=sp.identity(M,format='csc'); el=dict(g,A=sp.hstack([g['A'],E,-E]).tocsc(),c=np.r_[np.zeros(n),np.ones(2*M)],off=0.,lb=np.r_[g['lb'],np.zeros(2*M)],ub=np.r_[g['ub'],np.full(2*M,INF)],I=np.zeros(n+2*M,bool)); el['cn']=[f'c{i}' for i in range(n+2*M)]
T=time.time(); nf=ng=0; first=None; R=None
while time.time()-T<TL:
    a=run(q,TL-(time.time()-T)); first=a[3] if first is None else first
    if a[0]!='Optimal': R=('芯が '+a[0],a[3]); break
    x=np.zeros(n); x[k]=a[2]; z=dict(el,lb=el['lb'].copy(),ub=el['ub'].copy())
    for j in K: z['lb'][j]=z['ub'][j]=round(x[j])
    v=lp(z,tl=30.)
    if v[1]!='Optimal': R=('弾性 LP '+v[1],a[3]); break
    if v[0]>1e-6: nf+=1; d=v[3][K]; rhs=float(d@np.round(x[K]))-v[0]; row=d
    else:
        y=dict(g,lb=g['lb'].copy(),ub=g['ub'].copy())
        for j in K: y['lb'][j]=y['ub'][j]=round(x[j])
        b=run(y,min(15.,TL-(time.time()-T)))
        if b[0]!='Infeasible': R=(f'埋め直し {b[0]} {b[1]:.9g}',a[3]); break
        if not all(g['lb'][j]==0 and g['ub'][j]==1 for j in K): R=('no-good が使えない (一般の整数)',a[3]); break
        ng+=1; row=np.array([1. if round(x[j]) else -1. for j in K]); rhs=float(sum(round(x[j]) for j in K)-1)
    w=np.zeros(len(k)); w[[pos[j] for j in K]]=row; q=dict(q,A=sp.vstack([q['A'],sp.csr_matrix(w)]).tocsc(),rl=np.r_[q['rl'],-INF],ru=np.r_[q['ru'],rhs],rn=q['rn']+[f'cc{nf+ng}'])
print(p,'残す整数',len(K),'やり直し Farkas',nf,'no-good',ng,'芯の下界',first,'→',a[3],R or ('時間切れ',),round(time.time()-T,1),'秒',flush=True)

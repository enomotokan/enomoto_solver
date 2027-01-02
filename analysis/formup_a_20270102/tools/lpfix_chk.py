"""手 B の照合: 乱数の小さい MIP (大 M の行・等式・人数そろえの形) で、固定の前後の最適値を比べる。公開の最適解が固定と合うかも見る"""
from lib import *; import lpfix,os,time
W=os.environ['W']; rng=np.random.default_rng(7); t0=time.time(); n=hit=bad=0; cur=None; lpfix.read=lambda f:cur if f=='乱数' else read(f)
def mip(q):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('mip_rel_gap',0.); h.passModel(toh(q)); h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
while time.time()-t0<50:
    nb=int(rng.integers(3,9)); nc=int(rng.integers(1,5)); N=nb+nc; rows=[];rl=[];ru=[]
    for j in range(nb):
        for _ in range(int(rng.integers(1,4))):
            a=rng.integers(-4,5,nc).astype(float)
            if not a.any(): continue
            b=float(rng.integers(-3,4)); M=max(0.,np.maximum(a,0).sum()*3-b)+1; r={nb+k:a[k] for k in range(nc) if a[k]}; v=rng.random()<.5; r[j]=M if v else -M; rows.append(r);rl.append(-INF);ru.append(b+M if v else b)
    if rng.random()<.6: rows.append({nb+k:1. for k in range(nc)});rl.append(1.);ru.append(1. if rng.random()<.5 else INF)
    if rng.random()<.5: J=rng.choice(nb,min(3,nb),replace=False); rows.append({int(j):1. for j in J});rl.append(1.);ru.append(INF)
    M_=sp.lil_matrix((len(rows),N))
    for i,r in enumerate(rows):
        for j,v in r.items(): M_[i,j]=v
    c=np.r_[rng.integers(-5,6,nb),rng.integers(-1,2,nc)].astype(float); sn=highspy.ObjSense.kMinimize if rng.random()<.5 else highspy.ObjSense.kMaximize
    cur=dict(A=M_.tocsc(),c=c,lb=np.zeros(N),ub=np.r_[np.ones(nb),np.full(nc,3.)],rl=np.array(rl),ru=np.array(ru),I=np.r_[np.ones(nb,bool),np.zeros(nc,bool)],cn=[f'x{i}' for i in range(N)],rn=[f'r{i}' for i in range(len(rows))],off=0.,sense=sn)
    m,fix,_=lpfix.main('乱数','-',float(rng.integers(5,60)),5.,6,0); n+=1
    if not fix: continue
    hit+=1; q=dict(m,lb=m['lb'].copy(),ub=m['ub'].copy())
    for j,v in fix.items(): q['lb'][j]=q['ub'][j]=v
    a,b=mip(m),mip(q); bad+=a[0]!=b[0] or (a[0]=='Optimal' and abs(a[1]-b[1])>1e-6)
print('乱数',n,'固定が出た',hit,'違い',bad)
for p,f in (('app1-2','app_lpfix'),('neos-1354092','n135_fix')):
    k=read(f'{W}/w/{f}.mps'); m=read(f'{W}/mps/{p}.mps.gz'); X=dict(zip(m['cn'],np.load(f'{W}/w/{p}.opt.npy'))); x=np.array([X[c] for c in k['cn']]); print(p,'最適解が固定に反する最大',max((k['lb']-x).max(),(x-k['ub']).max()))

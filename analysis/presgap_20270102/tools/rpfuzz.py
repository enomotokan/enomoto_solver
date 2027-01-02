"""行の試し (ENOMOTO_MIP_ROWPROBE) の乱数の突き合わせ: python rpfuzz.py <始めの種> <件数>。HiGHS の最適値・実行不能と比べる。
小さい被覆・詰め込み・容量・つり合い・連続列つきの問題。標準エラーを読んで、試しが当たった (締めた) 件数も数える。"""
import os,sys,tempfile,re,json
os.environ.update(ENOMOTO_MIP_ROWPROBE='1',ENOMOTO_MIP_LOG='1',OPENBLAS_NUM_THREADS='1')
import numpy as np, highspy
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
INF=highspy.kHighsInf
def gen(s):
    r=np.random.default_rng(s); n=int(r.integers(14,46)); m=int(r.integers(8,40)); kind=r.integers(0,4); ng=int(r.integers(0,5)) if kind>1 else 0; nc=int(r.integers(0,6)) if kind in (1,3) else 0
    lb=np.zeros(n); ub=np.ones(n); I=np.ones(n,bool); g=r.permutation(n)[:ng+nc]
    lb[g[:ng]]=r.integers(-2,2,ng); ub[g[:ng]]=lb[g[:ng]]+r.integers(1,5,ng); I[g[ng:]]=False; ub[g[ng:]]=r.integers(1,6,nc)
    x0=np.array([r.integers(lb[j],ub[j]+1) if I[j] and r.random()<.5 else lb[j] for j in range(n)],float); R=[];lo=[];up=[]
    for i in range(m):
        k=int(r.integers(2,max(3,min(n,16)))); J=np.sort(r.choice(n,k,False)); t=r.integers(0,6)
        v=np.ones(k) if t<3 else r.integers(1,7,k).astype(float) if t<5 else r.choice([-1.,1.],k)
        if t==4: v*=r.choice([-1.,1.],k,p=[.25,.75])
        a=float(v@x0[J]); e=float(r.integers(0,3)) if r.random()<.85 else -1.
        w=r.integers(0,8)
        l,u=(-INF,a+e) if w<4 else (a-e,INF) if w<6 else (a,a) if w==6 else (a-e,a+max(e,0)+1)
        R.append((J,v)); lo.append(min(l,u)); up.append(max(l,u))
    c=r.integers(-9,10,n).astype(float); c[r.random(n)<.3]=0
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('mip_rel_gap',0.)
    for j in range(n): h.addCol(c[j],lb[j],ub[j],0,[],[]); h.changeColIntegrality(j,highspy.HighsVarType.kInteger if I[j] else highspy.HighsVarType.kContinuous)
    for (J,v),l,u in zip(R,lo,up): h.addRow(l,u,len(J),J.astype(np.int32),v)
    return h
def gen2(s):
    # 割り当て: 荷 j を枠 t に (0-1 か 0..d の整数)、容量 (ぎりぎり)・枠の本数・向きの混ざった差の行・連続列つき
    r=np.random.default_rng(s); nj=int(r.integers(5,11)); nt=int(r.integers(3,6)); gi=r.random()<.3; cont=r.random()<.3; d=r.integers(1,4,nj) if gi else np.ones(nj,int)
    w=r.integers(2,12,nj).astype(float); ok=r.random((nj,nt))<.85; ok[np.arange(nj),r.integers(0,nt,nj)]=True; X={}; h=highspy.Highs()
    for k,v in dict(output_flag=False,threads=1,mip_rel_gap=0.).items(): h.setOptionValue(k,v)
    def col(c,l,u,i): h.addCol(float(c),float(l),float(u),0,[],[]); h.changeColIntegrality(h.numVariables-1,highspy.HighsVarType.kInteger if i else highspy.HighsVarType.kContinuous); return h.numVariables-1
    def row(l,u,T): h.addRow(float(l),float(u),len(T),np.array([j for j,_ in T],np.int32),np.array([float(a) for _,a in T]))
    for j in range(nj):
        for t in range(nt):
            if ok[j,t]: X[j,t]=col(r.integers(-5,12),0,d[j],True)
    a=np.zeros((nj,nt),int)
    for j in range(nj):
        for _ in range(d[j]): a[j,r.choice(np.where(ok[j])[0])]+=1
    load=w@a; slack=r.integers(0,4,nt)
    for j in range(nj): T=[(X[j,t],1) for t in range(nt) if ok[j,t]]; row(d[j],d[j] if r.random()<.8 else INF,T)
    for t in range(nt):
        T=[(X[j,t],w[j]) for j in range(nj) if ok[j,t]]; o=[]
        if not T: continue
        if cont and r.random()<.6: y=col(r.integers(1,20),0,r.integers(1,4),False); o=[(y,-1)]
        row(-INF,load[t]+slack[t],T+o)
        L=[(k,-1 if gi and r.random()<.1 else 1) for k,_ in T]
        if r.random()<.8: q=sum(v*a[j,t] for (k,v),j in zip(L,[j for j in range(nj) if ok[j,t]])); row(-INF,q+r.integers(0,2),L)
    for t in range(nt-1):
        if r.random()<.5:
            T=[(X[j,t],1) for j in range(nj) if ok[j,t]]+[(X[j,t+1],-1) for j in range(nj) if ok[j,t+1]]; v=int(a[:,t].sum()-a[:,t+1].sum()); row(v-r.integers(0,2),v+r.integers(0,2),T) if r.random()<.5 else row(-INF,v+r.integers(0,2),T)
    return h
if len(sys.argv)>3: gen=gen2
d=Path(tempfile.mkdtemp()); a,k=int(sys.argv[1]),int(sys.argv[2]); bad=[];hit=ran=inf=0; err=os.open(str(d/'err'),os.O_RDWR|os.O_CREAT|os.O_TRUNC); keep=os.dup(2)
for s in range(a,a+k):
    h=gen(s); f=d/'p.mps'; h.writeModel(str(f)); h.run(); st=h.modelStatusToString(h.getModelStatus()); z=h.getInfo().objective_function_value
    m=bh._read_our_model(f)[0]; os.ftruncate(err,0); os.lseek(err,0,0); os.dup2(err,2); q=m.solve(None,False,20.,0.,None,1); os.dup2(keep,2)
    t=(d/'err').read_text(errors='replace'); g=re.search(r'ROWPROBE: .*?(\d+) tightened',t); ran+=bool(g); hit+=bool(g and int(g[1])); inf+=st=='Infeasible'
    ok=q['status']=='infeasible' if st=='Infeasible' else q['status']=='optimal' and abs(q['objective']-z)<=1e-5*(1+abs(z)) if st=='Optimal' else True
    if not ok: bad.append((s,st,z,q['status'],q['objective'],bool(g and int(g[1]))))
print(json.dumps(dict(a=a,k=k,ran=ran,hit=hit,inf=inf,bad=bad)))

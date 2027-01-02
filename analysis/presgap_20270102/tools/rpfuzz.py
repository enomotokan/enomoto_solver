"""行の試し (ENOMOTO_MIP_ROWPROBE) の乱数の突き合わせ: python rpfuzz.py <始めの種> <件数>。HiGHS の最適値・実行不能と比べる。
小さい被覆・詰め込み・容量・つり合い・連続列つきの問題。標準エラーを読んで、試しが当たった (締めた) 件数も数える。"""
import os,sys,tempfile,re,json
os.environ.setdefault('ENOMOTO_MIP_ROWPROBE','rick'); os.environ.update(ENOMOTO_MIP_LOG='1',OPENBLAS_NUM_THREADS='1')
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
def gen3(s):
    # 最大の荷 (makespan) 型: 大きな荷を少ない枠に割り当て、最大の荷を受ける列 z (整数か連続、枠ごとに割る数・向き・ずらしつき) にだけ主な費用を置く
    r=np.random.default_rng(s); nj=int(r.integers(4,10)); nt=int(r.integers(2,5)); h=highspy.Highs(); sg=1 if r.random()<.6 else -1
    for k,v in dict(output_flag=False,threads=1,mip_rel_gap=0.).items(): h.setOptionValue(k,v)
    def col(c,l,u,i): h.addCol(float(c),float(l),float(u),0,[],[]); h.changeColIntegrality(h.numVariables-1,highspy.HighsVarType.kInteger if i else highspy.HighsVarType.kContinuous); return h.numVariables-1
    def row(l,u,T): h.addRow(float(l),float(u),len(T),np.array([j for j,_ in T],np.int32),np.array([float(a) for _,a in T]))
    w=r.integers(5,30,(nj,nt)) if r.random()<.4 else np.repeat(r.integers(5,30,nj)[:,None],nt,1); W=int(w.sum(0).max()); X=[[col(r.integers(-1,2)*(r.random()<.2),0,1,True) for t in range(nt)] for j in range(nj)]
    for j in range(nj): row(1,1,[(k,1) for k in X[j]])
    for z in range(int(r.integers(1,3))):
        I=r.random()<.5; q=int(r.integers(1,6)); off=int(r.integers(-6,7)); ub=W//q+2; J=[t for t in range(nt) if r.random()<.85] or [0]
        y=col(sg*r.integers(1,9),off if sg>0 else off-ub,off+ub if sg>0 else off,I)
        for t in J: row(-INF,-sg*q*off,[(X[j][t],w[j,t]) for j in range(nj)]+[(y,-sg*q)])   # 荷 <= q |y - off|
    for _ in range(int(r.integers(0,6))):
        a,b=r.choice(nj,2,False); t=int(r.integers(nt)); row(-INF,1,[(X[a][t],1),(X[b][t],1)])
    return h
def gen4(s):
    # 本当の最適値は組の数え上げで出す (gen4.ex)。高い = 最適解を落とした、低い = 許容の使いすぎ。
    # 帯を突く型: 最大の荷の連続列 z の本当の端が、整った値 t のごくわずか (相対 1e-9〜1e-4) 手前に来る。荷の大きさ K は 1〜1e9、費用は大きめ、z を大きな係数で受ける列も置く
    r=np.random.default_rng(s); nj=int(r.integers(4,9)); nt=int(r.integers(2,4)); h=highspy.Highs(); K=10.**int(r.choice([0,0,1,4,6,9])); e=10.**r.uniform(-9,-4)
    for k,v in dict(output_flag=False,threads=1,mip_rel_gap=0.,primal_feasibility_tolerance=1e-9,mip_feasibility_tolerance=1e-9).items(): h.setOptionValue(k,v)
    def col(c,l,u,i): h.addCol(float(c),float(l),float(u),0,[],[]); h.changeColIntegrality(h.numVariables-1,highspy.HighsVarType.kInteger if i else highspy.HighsVarType.kContinuous); return h.numVariables-1
    def row(l,u,T): h.addRow(float(l),float(u),len(T),np.array([j for j,_ in T],np.int32),np.array([float(a) for _,a in T]))
    w=r.integers(5,30,nj)*1.; X=[[col(0,0,1,True) for t in range(nt)] for j in range(nj)]
    for j in range(nj): row(1,1,[(k,1) for k in X[j]])
    cz=float(r.integers(1,9)); z=col(cz/K,0,float(w.sum()*K) if r.random()<.7 else INF,False); d=w*K*(1-e*(r.random(nj)<.5))
    for t in range(nt): row(-INF,0,[(X[j][t],d[j]) for j in range(nj)]+[(z,-1)])
    import itertools
    zz=min(max(sum(d[j] for j in range(nj) if g[j]==t) for t in range(nt)) for g in itertools.product(range(nt),repeat=nj)); gen4.ex=cz/K*zz
    if r.random()<.6:   # v >= M (z - c): 帯の幅が M 倍で目的に出る
        M=10.**int(r.integers(1,5)); c=float(np.ceil(w.sum()/nt)+r.integers(0,4)); cv=float(r.integers(1,5)); v=col(cv,0,INF,False); gen4.ex+=cv*max(0.,M/K*zz-M*c); row(-INF,M*c,[(z,M/K),(v,-1)])
    return h
if len(sys.argv)>3: gen={'3':gen3,'4':gen4}.get(sys.argv[3],gen2)
d=Path(tempfile.mkdtemp()); a,k=int(sys.argv[1]),int(sys.argv[2]); over=[0]*4; under=[0]*4; bad=[];hit=ran=inf=cols=0; err=os.open(str(d/'err'),os.O_RDWR|os.O_CREAT|os.O_TRUNC); keep=os.dup(2)
for s in range(a,a+k):
    h=gen(s); f=d/'p.mps'; h.writeModel(str(f)); h.run(); st=h.modelStatusToString(h.getModelStatus()); z=h.getInfo().objective_function_value
    m=bh._read_our_model(f)[0]; os.ftruncate(err,0); os.lseek(err,0,0); os.dup2(err,2); q=m.solve(None,False,20.,0.,None,1); os.dup2(keep,2)
    t=(d/'err').read_text(errors='replace'); g=re.search(r'ROWPROBE: .*?(\d+) tightened',t); ran+=bool(g); hit+=bool(g and int(g[1])); inf+=st=='Infeasible'
    gc=re.search(r'ROWPROBE: .*?(\d+) columns tightened',t); hit=hit+bool(gc and int(gc[1])) if not(g and int(g[1])) else hit; cols+=bool(gc and int(gc[1]))
    ok=q['status']=='infeasible' if st=='Infeasible' else q['status']=='optimal' and abs(q['objective']-z)<=1e-5*(1+abs(z)) if st=='Optimal' else True
    if gen is gen4:
        dz=(q['objective']-gen4.ex)/(1+abs(gen4.ex)) if q['objective'] is not None else 9.; ok=True
        for i,c in enumerate((1e-7,1e-6,1e-5,1e-4)): over[i]+=int(dz>c); under[i]+=int(dz<-c)
        if dz>1e-5: ok=False; z=gen4.ex
    if not ok: bad.append((s,st,z,q['status'],q['objective'],bool(g and int(g[1]))))
print(json.dumps(dict(a=a,k=k,ran=ran,hit=hit,cols=cols,inf=inf,over=over,under=under,bad=bad),default=float))

"""chain_fl の照合: 乱数の線の問題 (容量つき/なしの入り口、両向きのつなぎ、つなぎの可変上限・上限、出口、ほかの行、需要 0 の行) で、置き換えの前後の最適値を比べる: python3 chain_chk.py 件数 種"""
from lib import *; from chain_fl import main; import sys
def run(z):
    h=highspy.Highs(); [h.setOptionValue(k,v) for k,v in dict(output_flag=False,threads=1,mip_rel_gap=0.,mip_abs_gap=1e-9).items()]; h.passModel(toh(z)); h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
R=np.random.default_rng(int(sys.argv[2])); ct=collections.Counter(); up=0
for it in range(int(sys.argv[1])):
    c=[];ub=[];I=[];rows=[];X=[];SH=[]
    for line in range(1+(R.random()<.4)):   # 2 本目の線は、1 本目の列を入り口・出口として共有する
        T=int(R.integers(3,6))
        def col(co,u,i): c.append(float(co)); ub.append(float(u)); I.append(i); return len(c)-1
        d=R.integers(0,8,T).astype(float); d[R.integers(T)]+=1; neg=R.random()<.25; eq=[[] for _ in range(T)]
        for t in range(T):
            for _ in range(int(R.integers(0,3)) if R.random()<.3 else 1):
                a=float(R.choice([1,1,2])); z=col(R.integers(-1,5),INF if R.random()<.7 else R.integers(2,20),False); eq[t].append((z,a)); M=float(R.choice([d.sum()+5,R.integers(3,12)]))
                if R.random()<.85: x=col(R.integers(0,20),1,True); X.append((x,z)); rows.append(([(z,1.),(x,-M)],-INF,0.))
            if R.random()<.2: x=col(R.integers(0,9),1,True); rows.append(([(z,1.),(x,-float(R.choice([d.sum()+5,4])))],-INF,0.)) if eq[t] else None   # 2 本目の可変上限
            if R.random()<.2: o=col(R.integers(-3,3),R.integers(1,6),False); eq[t].append((o,-1.))
        bl=R.random()<.6; gap=R.random()<.1
        for t in range(T-1):
            if gap and t==1 : pass
            for on,(a,b) in ((1,(t,t+1)),(bl,(t+1,t))):
                if not on: continue
                s=col(R.integers(0,4),INF if R.random()<.8 else R.integers(2,12),False); eq[a].append((s,-1.)); eq[b].append((s,1.))
                if R.random()<.3: v=col(R.integers(0,8),1,True); rows.append(([(s,1.),(v,-float(R.choice([d.sum()+9,6])))],-INF,0.))
        if R.random()<.15: a,b=R.choice(T,2,replace=False); z=col(R.integers(0,5),INF,False); eq[a].append((z,1.)); eq[b].append((z,float(R.choice([1,-1]))))   # 流れでない列 (同じ符号で 2 行) や、線を輪にする列
        if line:
            for z in R.choice(SH,min(len(SH),int(R.integers(1,4))),replace=False): eq[int(R.integers(T))].append((int(z),float(R.choice([1,1,-1]))))
        SH=list(range(len(c))); SH=[j for j in SH if not I[j]]
        for t in range(T): k=float(R.choice([1,1,1,2])); k=-k if neg else k; rows.append(([(j,a*k) for j,a in eq[t]],d[t]*k,d[t]*k))
    if X and R.random()<.5: P=[x for x,_ in X]; rows.append(([(x,1.) for x in P],-INF,float(R.integers(1,len(P)+1))))
    if X and R.random()<.4: rows.append(([(z,1.) for _,z in X if R.random()<.7] or [(X[0][1],1.)],-INF,float(R.integers(5,40))))
    n=len(c); A=sp.lil_matrix((len(rows),n)); 
    for i,(r,_,_) in enumerate(rows):
        for j,a in r: A[i,j]+=a
    m=dict(A=A.tocsc(),c=np.array(c),off=0.,lb=np.zeros(n),ub=np.array(ub),I=np.array(I),rl=np.array([r[1] for r in rows]),ru=np.array([r[2] for r in rows]),sense=highspy.ObjSense.kMinimize,cn=[f'x{i}' for i in range(n)],rn=[f'r{i}' for i in range(len(rows))])
    _,q,sub,_=main('','-',m,0)
    if not sub: ct['当たらない']+=1; continue
    a,b=run(m),run(q); ct[a[0]]+=1
    if a[0]!=b[0] or (a[0]=='Optimal' and abs(a[1]-b[1])>1e-4): print('違い',it,a,b); ct['違い']+=1; continue
    if a[0]=='Optimal': la,lb_=lp(m)[0],lp(q)[0]; up+=lb_>la+1e-5; assert lb_>=la-1e-5,it
print(dict(ct),'根の LP が上がった',up)

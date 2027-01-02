"""隠れたナップサックの行の確かめ: (1) 公開の最適解が破らない (2) 乱数の小さい流れの問題で最適値が変わらない、かつ最適解が行を破らない"""
from lib import *; from knap_vub import main; import os,gzip,time,sys
W=os.environ['W']
for p in ('nexp-150-20-8-5','50v-10','lotsize'):
    m,q,k,_=main(f'{W}/mps/{p}.mps.gz','-',1,None,0); x=np.load(f'{W}/w/{p}.opt.npy'); a=q['A'][m['A'].shape[0]:]@x; print(p,'足した行',k,'最適解の破れの最大',(q['rl'][m['A'].shape[0]:]-a).max(),flush=True)
rng=np.random.default_rng(5); t0=time.time(); n=bad=st=hit=0
def mip(q):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('mip_rel_gap',0.); h.passModel(toh(q)); h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
while time.time()-t0<45:
    V=int(rng.integers(2,6)); E=[(a,b) for a in range(V) for b in range(V) if a!=b and rng.random()<.7]; L=int(rng.integers(1,4)); ne=len(E); nc=ne*(1+L); rows=[];rl=[];ru=[]; both=rng.random()<.3
    if not ne: continue
    ub=np.ones(nc); ub[:ne]=INF; I=np.ones(nc,bool); I[:ne]=rng.random()<.3; gen=rng.random()<.4
    for e in range(ne):
        r={e:1.}
        if both and e+1<ne: r[e+1]=1.
        for k in range(L):
            j=ne+e*L+k; r[j]=-float(rng.integers(1,12)); 
            if gen and k==0: ub[j]=3.
        rows.append(r);rl.append(-INF);ru.append(0.)
        if rng.random()<.5 and not gen: rows.append({ne+e*L+k:1. for k in range(L)});rl.append(-INF);ru.append(1.)
    d=rng.integers(-9,10,V).astype(float); sg=rng.choice([-1.,1.])
    for v in range(V):
        r={}
        for e,(a,b) in enumerate(E):
            if b==v: r[e]=sg
            if a==v: r[e]=-sg
        if not r: continue
        rows.append(r); l,u=(d[v]-(15 if d[v]<=0 else 0),INF); l,u=(l,u) if rng.random()<.8 else (min(d[v],0.),INF); rl.append(l if sg>0 else -u); ru.append(u if sg>0 else -l)
    M=sp.lil_matrix((len(rows),nc))
    for i,r in enumerate(rows):
        for j,v in r.items(): M[i,j]=v
    c=np.r_[rng.integers(0,3,ne),rng.integers(0,20,nc-ne)].astype(float); m=dict(A=M.tocsc(),c=c,lb=np.zeros(nc),ub=ub,rl=np.array(rl),ru=np.array(ru),I=I,cn=[f'x{i}' for i in range(nc)],rn=[f'r{i}' for i in range(len(rows))],off=0.,sense=highspy.ObjSense.kMinimize)
    _,q,k,_=main('','-',1,m,0); n+=1
    if not k: continue
    hit+=1; a,b=mip(m),mip(q); bad+=a[0]!=b[0] or (a[0]=='Optimal' and abs(a[1]-b[1])>1e-5)
    if a[0]=='Optimal': st+=lp(q)[0]>lp(m)[0]+1e-6
print('乱数',n,'行を足した',hit,'違い',bad,'LP が強くなった',st)

exec(open('ro2.py').read())
import itertools
t=time.time(); SS=[S for k in range(1,6) for S in itertools.combinations(range(10),k) if k<5 or 0 in S]
for nm,NEED in (('片方向の大きい方',lambda a,b:b),('両方向の和の半分',lambda a,b:a/2)):
    with Pool(2) as P: R=P.map(cut,SS,chunksize=8)
    E=sp.lil_matrix((len(R),n))
    for i,(z,b) in enumerate(R): E[i,z]=1.
    q=dict(m); q['A']=sp.vstack([C,E]).tocsc(); q['rl']=np.r_[m['rl'],[b-1e-4 for _,b in R]]; q['ru']=np.r_[m['ru'],[INF]*len(R)]; q['rn']=list(m['rn'])+[f'K{i}' for i in range(len(R))]
    w=lp(q)[0]; print(nm,'切り口',len(R),'LP %.1f → %.1f 閉じ %.1f%%'%(v,w,100*(w-v)/(opt-v)),'公開解の破れ %.3g'%max(b-xs[z].sum() for z,b in R),'秒 %.1f'%(time.time()-t),flush=True); write(q,f'rococo.{"m" if nm[0]=="片" else "h"}.mps')

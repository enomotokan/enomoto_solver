import sys; sys.path.insert(0,'/home/user/enomoto_solver/analysis/presgap_20270102/tools')
from rowprobe import *
S=sys.argv[1]; src=open(S+'/rp2.py').read().split('\n'); exec(chr(10).join([src[2].split(';',1)[1].strip(),src[3]]))
print('基の伝播で動く',int((P.u!=o['ub']).sum()+(P.l!=o['lb']).sum()))
for k in range(5879,5895):
    i=m['rn'].index(f'R{k}'); J=AA.indices[AA.indptr[i]:AA.indptr[i+1]]; K=np.array([q[j] for j in J if m['cn'][j]<'C3540' ]); K=K[P.u[K]>.5]; sel.append(K)
    f=np.zeros(A.shape[1]); f[K]=1
    if k>=5891 and len(K): c=np.asarray((A!=0)@f).ravel(); n=np.diff(A.indptr); print(f'R{k} 自由',len(K),'行',[(int(n[r]),int(c[r]),o['rl'][r],o['ru'][r]) for r in np.where(c>=len(K))[0]][:4])
def zero(P,K):
    u=P.u.copy(); u[K]=0; return P.run(P.l,u,np.unique(np.concatenate([P.At.indices[P.At.indptr[j]:P.At.indptr[j+1]] for j in K])))
for it in range(3):
    for t in reversed(range(16)):
        K=sel[t][P.u[sel[t]]>.5]
        if (P.l[sel[t]]>.5).any(): print('周',it,f'y{t+1}','すでに 1 を含む'); continue
        g=zero(P,K) if len(K) else None; print('周',it,f'y{t+1}',len(K),'矛盾' if g is None else '—')
def eq(ks): R=sp.csr_matrix((np.ones(sum(len(sel[k]) for k in ks)),np.concatenate([sel[k] for k in ks]),np.cumsum([0]+[len(sel[k]) for k in ks])),shape=(len(ks),A.shape[1])); d=dict(o,cn=None,rn=None); d['A']=sp.vstack([o['A'],R]).tocsc(); d['rl']=np.r_[o['rl'],np.ones(len(ks))]; d['ru']=np.r_[o['ru'],np.ones(len(ks))]; return d
ks=[t for t in (12,13,14,15) if len(sel[t])]; d=eq(ks); print('最後の行を = 1 に: LP',lp(d)[:2],[len(x) for x in sel]); d['rn']=[f'R{i}' for i in range(len(d['rl']))]; write(d,S+'/forms/puriri_o2y.mps')

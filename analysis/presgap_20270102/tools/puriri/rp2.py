import sys; sys.path.insert(0,'/home/user/enomoto_solver/analysis/presgap_20270102/tools')
from rowprobe import *
S=sys.argv[1]; m=read(S+'/inst/neos-3216931-puriri.mps.gz'); o=read(S+'/work/puriri_o2.mps'); p=np.array(open(S+'/work/puriri_o2.mps.perm').read().split(),int); q=np.empty(len(p),int); q[p]=np.arange(len(p)); N={c:i for i,c in enumerate(m['cn'])}
P=Prop(o); A=P.A; AA=m['A'].tocsr(); sel=[]
for k in range(5879,5895):
    i=m['rn'].index(f'R{k}'); J=AA.indices[AA.indptr[i]:AA.indptr[i+1]]; K=np.array([q[j] for j in J if m['cn'][j]<'C3540' ]); K=K[P.u[K]>.5]; f=np.zeros(A.shape[1]); f[K]=1; c=np.asarray((A!=0)@f).ravel(); n=np.diff(A.indptr)
    w=[(int(n[r]),int(c[r]),o['rl'][r],o['ru'][r]) for r in np.where((c>=.95*len(K)))[0]]
    u=P.u.copy(); u[K]=0; rows=np.unique(np.concatenate([P.At.indices[P.At.indptr[j]:P.At.indptr[j+1]] for j in K])); g=P.run(P.l,u,rows); z=lp(dict(o,ub=u),tl=10)
    print(f'R{k}','自由',len(K),'含む行',w[:5],'全部 0 の伝播','矛盾' if g is None else f'動く {int((g[1]!=P.u).sum()+(g[0]!=P.l).sum())}','LP',z[1],round(z[0],1),flush=True); sel.append(K)
def eq(ks): R=sp.csr_matrix((np.ones(sum(len(sel[k]) for k in ks)),np.concatenate([sel[k] for k in ks]),np.cumsum([0]+[len(sel[k]) for k in ks])),shape=(len(ks),A.shape[1])); d=dict(o,cn=None,rn=None); d['A']=sp.vstack([o['A'],R]).tocsc(); d['rl']=np.r_[o['rl'],np.ones(len(ks))]; d['ru']=np.r_[o['ru'],np.ones(len(ks))]; return d
d=eq([12,13,14,15]); print('最後の 4 行を = 1 に: LP',lp(d)[:2]); d['rn']=[f'R{i}' for i in range(len(d['rl']))]; write(d,S+'/forms/puriri_o2y.mps')

import sys; sys.path.insert(0,'/home/user/enomoto_solver/analysis/presgap_20270102/tools')
from lib import *
S=sys.argv[1]; m=read(S+'/inst/neos-3216931-puriri.mps.gz'); N={c:i for i,c in enumerate(m['cn'])}; Y=[N[f'C{k}'] for k in range(3540,3556)]
z=lp(m); print('元',z[0],'y',np.round(z[2][Y],3))
l=m['lb'].copy(); l[Y[-4:]]=1; z=lp(dict(m,lb=l)); print('y13..16 = 1 だけ',z[0],np.round(z[2][Y],3)); print('C0013',z[2][N['C0013']])
h=hpre(m); w=lp(h); H={c:i for i,c in enumerate(h['cn'])}; print('HiGHS 後',w[0],'y',[(f'C{k}',round(w[2][H[f'C{k}']],3)) for k in range(3540,3556) if f'C{k}' in H])
o=read(S+'/work/puriri_o2.mps'); p=np.array(open(S+'/work/puriri_o2.mps.perm').read().split(),int); q=np.empty(len(p),int); q[p]=np.arange(len(p)); z=lp(o); print('当方 後',z[0],'off',o['off']); A=o['A'].tocsc()
for y in Y: k=q[y]; print(m['cn'][y],'当方',o['lb'][k],o['ub'][k],'目的',o['c'][k],'行の数',A.indptr[k+1]-A.indptr[k],'値',round(z[2][k],3))
A=m['A'].tocsr()
from collections import Counter
# y = 1 を強いる行: 和の下限を持つ行
for i in range(A.shape[0]):
    a=A.indices[A.indptr[i]:A.indptr[i+1]];
    if m['rl'][i]>0 and len(a)>1 : pass
print('rl>0 の行',Counter((int(np.diff(A.indptr)[i]),m['rl'][i],m['ru'][i]) for i in range(A.shape[0]) if m['rl'][i]>0).most_common(20))

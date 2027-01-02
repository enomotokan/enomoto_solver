from lib import *; import pickle,json
h=pickle.load(open('doon_h.pkl','rb')); Z=json.load(open('sh.json')); print(len(Z),collections.Counter(h['c'][Z]), 'cost0',(h['c']==0).sum())
A=h['A'].tocsr();C=h['A'].tocsc()
print(collections.Counter((A[i].nnz,h['rl'][i],h['ru'][i]) for j in Z for i in C.indices[C.indptr[j]:C.indptr[j+1]]).most_common(40))
for off,nm in ((0,'既定'),(1<<15,'試し固定なし')):
    q=dict(h); q['ub']=h['ub'].copy(); q['ub'][Z]=0; g=hpre(q,off); print(nm,stat(g),'LP',lp(g)[:2],'0cost',(g['c']==0).sum(),flush=True); pickle.dump(g,open(f'doon_s{off}.pkl','wb')); K=kinds(g,14)

from lib import *; import pickle
exec(open('d3.py').read().split("m=pickle")[0].replace('from lib import *; ','').replace('def merge(','def bigm('))
m=read('../inst/neos-2746589-doon.mps'); g=read('dp2.mps'); h=pickle.load(open('doon_h.pkl','rb')); N={x:i for i,x in enumerate(m['cn'])}
lo,up,drop,_=bigm(h); z=sorted(lo)[0]; zs=sorted(lo)
def show(nm,q,K):
    A=q['A'].tocsr(); C=q['A'].tocsc(); r=collections.Counter(i for x in K for i in C.indices[C.indptr[x]:C.indptr[x+1]])
    print(nm,'K',len(K),[(c,A[i].nnz,q['rl'][i],q['ru'][i],collections.Counter(A[i].data.tolist()).most_common(4),[(q['cn'][j],q['lb'][j],q['ub'][j]) for j in A[i].indices if j not in K][:3]) for i,c in r.most_common(6)])
for z in zs[:1]+zs[60:61]:
  for nm,D in (('入',lo[z]),('出',up[z])):
    K=set(D); show(nm+' HiGHS 後',h,K); O={N[h['cn'][x]] for x in K}; show(nm+' 元',m,O); show(nm+' 当方の前処理後',g,{x for x in O if g['lb'][x]<g['ub'][x]})

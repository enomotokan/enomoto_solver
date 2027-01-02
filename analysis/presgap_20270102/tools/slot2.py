import sys
from lib import *; import pickle,time
exec(open('d3.py').read().split("m=pickle")[0].replace('from lib import *; ','').replace('def merge(','def bigm('))
h=pickle.load(open('doon_h.pkl','rb')); lo,up,drop,_=bigm(h); A=h['A'].tocsr(); C=h['A'].tocsc(); w=int(sys.argv[1]); cnt=collections.Counter()
hh=highspy.Highs(); hh.setOptionValue("output_flag",False); hh.setOptionValue("threads",1); q=dict(h); q['I']=np.zeros(len(h['c']),bool); q['c']=np.zeros(len(h['c'])); q['sense']=highspy.ObjSense.kMinimize; q['off']=0.; hh.passModel(toh(q)); n=len(h['c'])
for k,z in enumerate(sorted(lo)):
    K=set(lo[z]); r=collections.Counter(i for x in K for i in C.indices[C.indptr[x]:C.indptr[x+1]]); i=max((i for i in r if h['rl'][i]==h['ru'][i]==0),key=lambda i:r[i]); J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
    P,Q=J[V>0],J[V<0]; nm=[]
    for X in (P,Q):
        rows=[t for t in set.intersection(*[set(C.indices[C.indptr[x]:C.indptr[x+1]].tolist()) for x in X]) if h['ru'][t]==1]
        nm.append([(h['rn'][t],A[t].nnz,h['rl'][t],h['ru'][t],sorted(set(A[t].data))[:3]) for t in rows])
    cnt[bool(nm[0]),bool(nm[1])]+=1
    if k%4!=w: continue
    t=time.time(); hh.changeColsCost(n,np.arange(n,dtype=np.int32),np.array([-1. if j in set(P.tolist()) else 0. for j in range(n)])); hh.setOptionValue("time_limit",hh.getRunTime()+25.); hh.run(); print(k,h['cn'][z],len(P),len(Q),'行',nm,'LP での最大の和',-hh.getInfo().objective_function_value,hh.modelStatusToString(hh.getModelStatus()),round(time.time()-t,1),flush=True)
if w==0: print(cnt)

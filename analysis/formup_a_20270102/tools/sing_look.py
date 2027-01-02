from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/sing44.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); C=m['A'].tocsc(); x=np.load(f'{W}/w/sing44.opt.npy'); r=lp(m,tl=80); y=r[2]; print(r[:2]); I=m['I']; c=m['c']
def typ(j):
    R=C.indices[C.indptr[j]:C.indptr[j+1]]; t=[]
    for i in R:
        s,e=A.indptr[i:i+2]; b=I[A.indices[s:e]]; v=A.data[s:e][A.indices[s:e]==j][0]
        t.append(('容量' if e-s==2 and not b.all() else '需要' if not b.all() else '論理')+('+' if v>0 else '-'))
    return ('0-1 ' if I[j] else '連続 ')+' '.join(f'{k}{n}' for k,n in sorted(collections.Counter(t).items()))
G=collections.defaultdict(lambda:[0,0.,0.,0])
for j in np.where(c)[0]: t=typ(j); G[t][0]+=1; G[t][1]+=c[j]*x[j]; G[t][2]+=c[j]*y[j]; G[t][3]+=int(1e-6<y[j]<1-1e-6) if I[j] else 0
for t,v in sorted(G.items(),key=lambda a:-abs(a[1][1]-a[1][2]))[:12]: print(t,'列',v[0],'最適',round(v[1]),'LP',round(v[2]),'差',round(v[1]-v[2]),'分数',v[3])
print('分数の 0-1',int(((y>1e-6)&(y<1-1e-6)&I).sum()),'/',I.sum()); w=[(-A.data[k] if 0 else 0)]
lohi=collections.defaultdict(dict)
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]
    if e-s==2 and not I[A.indices[s:e]].all() :
        J=A.indices[s:e]; V=A.data[s:e]; k=0 if I[J[0]] else 1; u=-V[k]/V[1-k]; lohi[J[1-k],J[k]]['up' if (m['ru'][i]==0)==(V[1-k]>0) else 'lo']=u
q=[(v.get('lo',0),v.get('up',0)) for v in lohi.values()]; print('出力の下限と上限が同じ',sum(abs(a-b)<1e-6*max(1,abs(b)) for a,b in q),'/',len(q),q[:12])

from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/lotsize.pkl','rb')); A=m['A'].tocsr(); N=m['cn']; x=np.load(f'{W}/w/lotsize.opt.npy')
def sh(i): s,e=A.indptr[i:i+2]; return m['rn'][i]+' '+' '.join(f"{v:+g}{N[j]}" for j,v in list(zip(A.indices[s:e],A.data[s:e]))[:9])+f" {m['rl'][i]} {m['ru'][i]} ({e-s})"
for i in list(range(0,4))+list(range(58,64))+list(range(598,604))+list(range(1195,1202))+list(range(1790,1800)): print(sh(i))
last=[i for i in range(A.shape[0]) if m['ru'][i]>1 and m['ru'][i]<200 and m['rl'][i]==-INF and m['I'][A.indices[A.indptr[i]:A.indptr[i+1]]].all()]; [print('個数',sh(i)) for i in last]
B=collections.Counter(); 
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
    if len(J)==2: B[(J.min()//600,J.max()//600,round(V.min()))]+=1
print(B.most_common(30))
for a,b in ((0,600),(600,1195),(1195,1790),(1790,2390),(2390,2985)): c=m['c'][a:b]; v=x[a:b]; print(a,b,'費用',np.unique(c)[:12],len(np.unique(c)),'最適の非零',(v>1e-6).sum(),'費用の和',(c*v).sum())
d=m['rl'][(m['rl']==m['ru'])]; print('需要',len(d),d.reshape(10,60)[:3])

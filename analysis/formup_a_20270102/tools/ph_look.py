from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/physiciansched3-3.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); A.eliminate_zeros(); C=A.tocsc(); x=np.load(f'{W}/w/physiciansched3-3.opt.npy')
def sh(i,k=14): s,e=A.indptr[i:i+2]; return f"{m['rn'][i]} n={e-s} "+' '.join(f"{v:+.4g}{N[j]}" for j,v in list(zip(A.indices[s:e],A.data[s:e]))[:k])+f" [{m['rl'][i]:g},{m['ru'][i]:g}]"
o=np.where(m['c'])[0][0]; print('目的',N[o],m['c'][o],x[o]); Q=[o]; seen={o}; dep=0
I=[i for i in C.indices[C.indptr[o]:C.indptr[o+1]]]; [print(' ',sh(i,20)) for i in I[:3]]
# 目的の定義の等式を展開
i=I[0]; s,e=A.indptr[i:i+2]; T=[(j,v) for j,v in zip(A.indices[s:e],A.data[s:e]) if j!=o]; print('項',len(T),'整数',sum(m['I'][j] for j,_ in T),'係数',collections.Counter(round(float(v),3) for _,v in T).most_common(12)); r=None
con=sorted(((abs(v*x[j]),N[j],float(v),x[j]) for j,v in T),reverse=True)[:12]; print('最適解での寄与',con)
for _,n,_,_ in con[:3]:
    j=N.index(n); R=C.indices[C.indptr[j]:C.indptr[j+1]]; print('列',n,m['lb'][j],m['ub'][j],'行',len(R)); [print('    ',sh(k)) for k in R[:5]]

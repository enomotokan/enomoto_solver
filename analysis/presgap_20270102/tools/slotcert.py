"""doon: 枠ごとの「入る和 <= 1」が元の問題の行から出ることを、LP の双対を小さい分数に丸めて有理数で確かめる (行の無い枠を含む全部)。work の場所で: python slotcert.py <元の MPS> <組の番号 0..3>
目的は列ごとの小さい重みで崩し、0-1 の行 (係数が整数) だけを使う緩和にして速くする"""
from lib import *; import pickle,sys,time
from fractions import Fraction as F
m=read(sys.argv[1]); h=pickle.load(open('doon_h.pkl','rb')); N={x:i for i,x in enumerate(m['cn'])}; A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1)
# 0-1 だけの行 (係数 ±1)
ok=np.array([B[A.indices[a:b]].all() and (np.abs(A.data[a:b])==1).all() for a,b in zip(A.indptr[:-1],A.indptr[1:])]); R=np.where(ok)[0]; M=A[R]; n=A.shape[1]; print('使う行',len(R),collections.Counter(zip(m['rl'][R],m['ru'][R])).most_common(5),flush=True)
q=dict(A=M.tocsc(),c=np.zeros(n),lb=np.zeros(n),ub=np.full(n,INF),rl=m['rl'][R],ru=m['ru'][R],I=np.zeros(n,bool)); hh=highspy.Highs(); hh.setOptionValue("output_flag",False); hh.setOptionValue("threads",1); hh.passModel(toh(q))
H=h['A'].tocsr(); C=h['A'].tocsc(); bal=[]; z=[j for j in range(len(h['c'])) if h['I'][j] and not (h['lb'][j]==0 and h['ub'][j]==1)]
O=m['A'].tocsc()
for k,j in enumerate(z):
    if k%4!=int(sys.argv[2]): continue
    big=[i for i in C.indices[C.indptr[j]:C.indptr[j+1]]]; X=[int(x) for i in big for x in H.indices[H.indptr[i]:H.indptr[i+1]] if x!=j]; X=[N[h['cn'][x]] for x in X]
    r=collections.Counter(i for x in X for i in O.indices[O.indptr[x]:O.indptr[x+1]] if ok[i] and m['rl'][i]==m['ru'][i]==0); i=r.most_common(1)[0][0]; J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]; P=set(J[V>0].tolist())
    c=np.array([-1. if t in P else 0. for t in range(n)]); t=time.time(); hh.changeColsCost(n,np.arange(n,dtype=np.int32),c); hh.run(); y=-np.array(hh.getSolution().row_dual)
    f=[(i,F(float(v)).limit_denominator(1000)) for i,v in enumerate(y) if abs(v)>1e-9]; w=collections.defaultdict(F); rhs=F(0); good=True
    for i,v in f:
        b=q['ru'][i] if v>0 else q['rl'][i]
        if abs(b)>=1e25: good=False; break
        rhs+=v*F(float(b))
        for a,d in zip(M.indices[M.indptr[i]:M.indptr[i+1]],M.data[M.indptr[i]:M.indptr[i+1]]): w[int(a)]+=v*int(d)
    good=good and all(w[t]>=1 for t in P) and all(v>=0 for v in w.values())
    print(k,h['cn'][j],len(P),'証明' if good else '失敗',rhs,'使う行',len(f),'分母',max((v.denominator for _,v in f),default=0),'係数',collections.Counter(str(v) for _,v in f).most_common(4),round(time.time()-t,1),flush=True)

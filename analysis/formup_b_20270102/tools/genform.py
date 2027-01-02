"""一般形の小さな確かめ: 塊 (選びの組 S、列 Y、k ごとの行) について、m_k(g) = min{g·y : P_k} と、LP 点 (z*, y*) を切る g を小さな LP (Σ_k z_k P_k に入るか) の双対から自動で得る。
rahue の塊 (w_k >= x+z_k-1, w_k <= x, w_k <= z_k) で、P (Σ_T w >= x - Σ_{S-T} z) と R (Σ w <= x) の向きを、規則を与えずに出せるかを見る"""
from lib import *
import itertools
def solve(c,A,lo,hi,rl,ru):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); m=dict(A=sp.csc_matrix(A),c=np.array(c,float),lb=np.array(lo,float),ub=np.array(hi,float),rl=np.array(rl,float),ru=np.array(ru,float),I=np.zeros(len(c),bool)); h.passModel(toh(m)); h.run(); s=h.getSolution(); return h.getInfo().objective_function_value,np.array(s.col_value),np.array(s.row_dual)
def mk(g,P,lo,hi): A=np.array([a for a,_ in P]) if P else np.zeros((1,len(g))); return solve(g,A,lo,hi,[d for _,d in P] or [0],[INF]*max(1,len(P)))[0]
def sep(Ps,lo,hi,z,y):
    """min Σ|s| : Σ_k y^k + s = y*、y^k in z_k P_k。双対 g が切る向き。0 なら凸包の中"""
    n=len(y); K=len(Ps); N=n*K+2*n; R=[];rl=[];ru=[]
    for j in range(n):
        r=np.zeros(N); r[[k*n+j for k in range(K)]]=1; r[n*K+j]=1; r[n*K+n+j]=-1; R.append(r); rl.append(y[j]); ru.append(y[j])
    for k,P in enumerate(Ps):
        for a,d in list(P)+[(e,l) for e,l in zip(np.eye(n),lo)]+[(-e,-u) for e,u in zip(np.eye(n),hi)]:
            r=np.zeros(N); r[k*n:k*n+n]=a; R.append(r); rl.append(d*z[k]); ru.append(INF)
    v,x,du=solve(np.r_[np.zeros(n*K),np.ones(2*n)],np.array(R),np.r_[np.full(n*K,-INF),np.zeros(2*n)],np.full(N,INF),rl,ru); return v,-du[:n]
K=4; n=K+1; e=np.eye(n); lo=np.zeros(n); hi=np.ones(n)
for T in (range(4),range(3)):
    Ps=[]
    for k in range(K):
        P=[(e[n-1]-e[j],0.) for j in T]                          # w_j <= x
        P+=[(-e[j],0.) for j in T if j!=k]                       # w_j <= z_j = 0
        if k in T: P.append((e[k]-e[n-1],0.))                    # w_k >= x
        P+=[(-e[j],0.) for j in range(K) if j not in T]; Ps.append(P)
    g=np.r_[np.ones(K),-1.]; print('T =',list(T),'m(Σw-x) =',[mk(g,P,lo,hi) for P in Ps],' m(x-Σw) =',[mk(-g,P,lo,hi) for P in Ps])
    for nm,z,y in (('w を全部 0 にするずる',np.full(K,.25),np.r_[np.zeros(K),1.]),('w を全部 z にするずる',np.full(K,.25),np.r_[np.where(np.isin(range(K),list(T)),.25,0),.25])):
        v,g=sep(Ps,lo,hi,z,y); m=[mk(g,P,lo,hi) for P in Ps]; print('  ',nm,'距離',round(v,4),'出た向き',g.round(3)+0.,'m',np.round(m,3)+0.,'破れ',round(float(np.dot(z,m)-g@y),4))

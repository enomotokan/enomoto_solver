"""app1-2: 両立しない対の証明を有理数で確かめる。対の行をまとめた D (w は 5 点の単体) について、y >= 0 で Dᵀ y がどの成分も正なら max_k (D w)_k > 0 がすべての w で成り立つ"""
from lib import *; import pickle,os; from fractions import Fraction as F
W=os.environ['W']; G,w,emp,box,conf=pickle.load(open(f'{W}/w/app_poly.pkl','rb')); DD={t:D for t,D,_ in G}; ok=bad=0; mg=[]
def cert(D):
    k,n=D.shape; A=sp.csc_matrix(np.vstack([np.c_[D.T,-np.ones(n)],np.r_[np.ones(k),0][None]]))   # max e, Dᵀy >= e, Σy = 1
    m=dict(A=A,c=np.r_[np.zeros(k),-1.],lb=np.r_[np.zeros(k),-1.],ub=np.ones(k+1),rl=np.r_[np.zeros(n),1],ru=np.r_[np.full(n,INF),1],I=np.zeros(k+1,bool))
    return lp(m)
for a,b in conf:
    D=np.vstack([DD[a],DD[b]]); r=cert(D); y=[F(max(v,0.)).limit_denominator(10**12) for v in r[2][:D.shape[0]]]; s=sum(y)
    e=min(sum(F(float(D[k,j]))*y[k] for k in range(len(y)) if y[k]) for j in range(D.shape[1]))/s; ok+=e>0; bad+=e<=0; mg.append(float(e))
mg.sort(); print('対',len(conf),'有理数で余裕が正',ok,'だめ',bad,'小さい順',[f'{v:.2g}' for v in mg[:6]])

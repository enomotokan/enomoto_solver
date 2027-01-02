"""app1-2: 両立しない対の判定の余裕 (min_w max(D_s w, D_t w))、最適解が足した式を守るか"""
from lib import *; import pickle,os
W=os.environ['W']; G,w,emp,box,conf=pickle.load(open(f'{W}/w/app_poly.pkl','rb')); DD={t:D for t,D,_ in G}
def marg(D):
    k=len(D); M=sp.csc_matrix(np.vstack([np.r_[np.ones(5),0],np.c_[D,-np.ones(k)]])); return lp(dict(A=M,c=np.r_[np.zeros(5),1.],lb=np.r_[np.zeros(5),-1.],ub=np.ones(6),rl=np.r_[1,np.full(k,-INF)],ru=np.r_[1,np.zeros(k)],I=np.zeros(6,bool)))[0]
v=sorted(marg(np.vstack([DD[a],DD[b]])) for a,b in conf); print('対の余裕 小さい順',[f'{x:.2g}' for x in v[:25]],'1e-5 未満',sum(x<1e-5 for x in v))
k=read(f'{W}/w/app_fixclq.mps'); m=read(f'{W}/mps/app1-2.mps.gz'); N=dict(zip(m['cn'],np.load(f'{W}/w/app1-2.opt.npy'))); x=np.array([N[c] for c in k['cn']]); a=k['A']@x; print('最適解の破れ',max((k['rl']-a).max(),(a-k['ru']).max(),(x-k['ub']).max()),k['c']@x)

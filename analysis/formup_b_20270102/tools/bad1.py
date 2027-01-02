import sys; p=sys.argv[1]; sys.argv=['rowblk.py']
import rowblk as r
from lib import *
m=read(f'../mps/{p}.mps.gz'); k,xs=r.best(p,m); M0=m['A'].shape[0]; G=r.G; rng=np.random.default_rng(1); print('公開解',k)
for it in range(3):
    v,x,pi=r.lpx(m); A0=m['A'].tocsr()[:M0]; C0=A0.tocsc(); G.update(A=m['A'],c=m['c'],lb=m['lb'],ub=m['ub'],rl=m['rl'],ru=m['ru'],I=m['I'],pi=pi,x=x); act=np.flatnonzero(abs(pi[:M0])>1e-9); sd=rng.choice(act,min(40,len(act)),replace=False); new=[]
    for s in sd:
        R,K=r.grow(int(s),A0,C0,x,abs(pi)>1e-9,100,900); K,g,b,l,_=r.solve((R,K))
        if abs(g).max()>0 and abs(b)<1e15 and b-l>1e-6*max(abs(g).max(),abs(l)):
            new.append((K,g,b)); d=b-float(g@xs[K])
            if d>1e-5*max(abs(g).max(),abs(b)):
                S=m['A'].tocsr()[R][:,K]; a=S@xs[K]; print('回',it,'行',len(R),'列',len(K),'下界',b,'公開解の値',float(g@xs[K]),'LP の値',l,'g の範囲',abs(g[g!=0]).min(),abs(g).max(),'束の行の破れ %.1e'%max((m['rl'][R]-a).max(),(a-m['ru'][R]).max()),'行の係数',abs(S.data).min(),abs(S.data).max(),'列の上限の最大',m['ub'][K][m['ub'][K]<1e20].max(initial=0))
                for tol in (1e-6,1e-9):
                    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('mip_feasibility_tolerance',tol); h.setOptionValue('primal_feasibility_tolerance',tol); h.setOptionValue('dual_feasibility_tolerance',tol); h.setOptionValue('time_limit',10.); h.setOptionValue('mip_rel_gap',0.)
                    h.passModel(toh(dict(A=S.tocsc(),c=g,lb=m['lb'][K],ub=m['ub'][K],rl=m['rl'][R],ru=m['ru'][R],I=m['I'][K]))); h.run(); print('   許容差',tol,h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,h.getInfo().mip_dual_bound)
    if not new: break
    E=sp.lil_matrix((len(new),len(m['c'])))
    for i,(K,g,b) in enumerate(new): E[i,K]=g
    m['A']=sp.vstack([m['A'],E]).tocsc(); m['rl']=np.r_[m['rl'],[b-1e-6*max(abs(g).max(),abs(b)) for _,g,b in new]]; m['ru']=np.r_[m['ru'],[INF]*len(new)]; m['rn']=list(m['rn'])+[f'L{it}_{i}' for i in range(len(new))]

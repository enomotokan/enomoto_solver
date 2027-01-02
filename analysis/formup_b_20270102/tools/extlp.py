"""写しの形の LP: python3 extlp.py 問題 raw|pre [LP の秒] → JSON。force で、箱が有限の 2 列の組を全部写しにする (選びの凸包そのもの)"""
import sys,json,time; from lib import *; import fam
p,form=sys.argv[1:3]; tl=float(sys.argv[3]) if len(sys.argv)>3 else 30; m=read(f'../mps/{p}.mps.gz'); m=hpre(m) if form=='pre' else m; q,_=fam.merge(m); r=dict(p=p,form=form,m=q['A'].shape[0],nnz=int(q['A'].nnz)); r['lp0']=lp(q,tl=tl)[:2]
for nm,f in (('auto',False),('force',True)):
    X=[]; t=time.time(); G,F,c,K,drop=fam.detect(q,ext=X,force=f); M,b=fam.mat(F,len(q['c'])) if F else (sp.csr_matrix((0,len(q['c']))),np.zeros(0)); z=fam.rep(q,M,b,drop); z=fam.addext(z,X) if X else z; r[nm]=(len(X),len(F),len(drop),z['A'].shape[0],int(z['A'].nnz),*lp(z,tl=tl)[:2],round(time.time()-t,1))
print(json.dumps(r))

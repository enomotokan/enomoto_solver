"""手 B の固定のうち、1 行ずつの範囲の伝播 (全部の行、変わらなくなるまで。普通の試し固定) でも実行不能と分かる数: python3 prop_cmp.py 問題 秒 [前処理 0/1]"""
from lib import *; from lpfix import main; import os,sys,time
W=os.environ['W']; p=sys.argv[1]; m,fix,el=main(f'{W}/all/{p}.mps.gz','-',20000,float(sys.argv[2]),6,0,int(sys.argv[3]) if len(sys.argv)>3 else 1)
A=m['A'].tocoo(); r,c,v=A.row,A.col,A.data; M=A.shape[0]; n=A.shape[1]; pv=v>0; I=m['I']
def infeas(j,val,rounds=200):
    l,u=m['lb'].astype(float).copy(),m['ub'].astype(float).copy(); l[j]=u[j]=val
    for k in range(rounds):
        lo=np.where(pv,l[c],u[c]); hi=np.where(pv,u[c],l[c]); a=v*lo; b=v*hi; il=np.abs(lo)>=1e20; ih=np.abs(hi)>=1e20; a[il]=0; b[ih]=0
        mn=np.bincount(r,a,M); mx=np.bincount(r,b,M); nl=np.bincount(r,il,M); nh=np.bincount(r,ih,M); tol=1e-6
        if ((nl==0)&(mn>m['ru']+tol*np.maximum(1,np.abs(m['ru'])))).any() or ((nh==0)&(mx<m['rl']-tol*np.maximum(1,np.abs(m['rl'])))).any(): return True,k
        rm=mn[r]-a; ro=nl[r]-il; xm=mx[r]-b; xo=nh[r]-ih
        with np.errstate(all='ignore'):
            t=np.where((ro==0)&(m['ru'][r]<1e20),(m['ru'][r]-rm)/v,np.nan); s=np.where((xo==0)&(m['rl'][r]>-1e20),(m['rl'][r]-xm)/v,np.nan)
        U=np.fmin(np.where(pv,t,np.inf),np.where(~pv,s,np.inf)); L=np.fmax(np.where(~pv,t,-np.inf),np.where(pv,s,-np.inf))
        nu=u.copy(); nL=l.copy(); np.fmin.at(nu,c,U); np.fmax.at(nL,c,L); nu=np.where(I,np.floor(nu+1e-6),nu); nL=np.where(I,np.ceil(nL-1e-6),nL)
        if (nL>nu+1e-6).any(): return True,k
        ch=((nu<u-1e-6*np.maximum(1,np.abs(u)))|(nL>l+1e-6*np.maximum(1,np.abs(l)))).any(); u=np.minimum(nu,u); l=np.maximum(nL,l)
        if not ch: return False,k
    return False,rounds
t=time.time(); R=[infeas(j,1-x) for j,x in fix.items() if time.time()-t<30]; print(p,'手 B の固定',len(fix),round(el,1),'秒。調べた',len(R),'伝播でも出る',sum(a for a,_ in R),'周 最大',max([k for _,k in R],default=0),round(time.time()-t,1),'秒',flush=True)

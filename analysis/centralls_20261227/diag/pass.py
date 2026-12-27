# python3 pass.py 中心…: HiGHS の中心との差と、番号の順・x0 からの直線探索で何点目に通るか
import runpy,sys,numpy as np
fs=sys.argv[1:]; D=__import__('os').environ['CLS_DIR']+'/'
sys.argv=['x',D+'irish0']; g=runpy.run_path(__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/../offline.py',run_name='x'); globals().update({k:v for k,v in g.items() if not k.startswith('__')})
c=np.loadtxt(D+'irish0_con.txt'); fi=(lo0<up0)&isint
def path(xc):
    al=0.; k=0; best=0
    while True:
        k+=1; r=np.zeros(n); nx=1.; reached=True
        for j in ints:
            a,b=x0[j],xc[j]
            if up_l[j]==0: r[j]=np.ceil(max(a,b)-1e-6); continue
            if dn_l[j]==0: r[j]=np.floor(min(a,b)+1e-6); continue
            r[j]=np.floor((1-al)*a+al*b+.5)
            if r[j]==np.floor(b+.5): continue
            reached=False; t=(r[j]+.5+1e-6-a)/abs(b-a)
            if al+1e-2<t<nx: nx=t
        res=prop(ints,r,lo0.copy(),up0.copy(),isint,R.indptr,R.indices,R.data,M.indptr,M.indices,rlo,rup)
        kk=res[0] if isinstance(res,tuple) else res
        if kk is None or kk>=len(ints): return f'PASS point {k} alpha {al:.4f}'
        best=max(best,kk)
        if reached or al>=1: return f'fail {k} points, furthest int {best}'
        al=nx
for f in [D+'irish0_con.txt']+fs:
    o=np.loadtxt(f); d=np.abs(o-c)[fi]; print(f.split('/')[-1],'|d| med/max',np.round([np.median(d),d.max()],4),'rnd diff',int((np.floor(o+.5)!=np.floor(c+.5))[fi].sum()),path(o),flush=True)

import runpy,sys,numpy as np,time
fs=sys.argv[1:]; D=__import__('os').environ['CLS_DIR']+'/'
sys.argv=['x',D+'irish0']; g=runpy.run_path(__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/../offline.py',run_name='x'); globals().update({k:v for k,v in g.items() if not k.startswith('__')})
U=(up_l==0)&isint; L=(dn_l==0)&~(up_l==0)&isint
for f in fs:
    c=np.loadtxt(D+f); act=isint&~U&~L&(np.floor(c+.5)!=np.floor(x0+.5))
    # 本当の変わり目 (0〜1) を全部
    with np.errstate(all='ignore'): t=np.where(c>x0,(np.floor(x0+.5)+.5-x0)/(c-x0),(x0-np.floor(x0+.5)+.5)/(x0-c))[act]
    A=np.unique(np.round(np.r_[0,t[(t>0)&(t<1)]],9)); A1=A[(A>.58)&(A<.68)]; B=(A1[:-1]+A1[1:])/2; good=[]; t0=time.time()
    for a,b,mid in zip(A1[:-1],A1[1:],B):
        r=np.zeros(n); r[ints]=np.floor((1-mid)*x0[ints]+mid*c[ints]+.5); r[U]=np.ceil(np.maximum(x0,c)[U]-1e-6); r[L]=np.floor(np.minimum(x0,c)[L]+1e-6)
        if prop(ints,r,lo0.copy(),up0.copy(),isint,R.indptr,R.indices,R.data,M.indptr,M.indices,rlo,rup)[1]<0: good.append((a,b))
    print(f'{f:16} breaks {len(A)} ([.58,.68] {len(A1)}) pass {len(good)} width {sum(b-a for a,b in good):.4f}',[(round(a,4),round(b,4)) for a,b in good][:6],f'{(time.time()-t0)/max(1,len(B))*1e3:.0f}ms/pt',flush=True)

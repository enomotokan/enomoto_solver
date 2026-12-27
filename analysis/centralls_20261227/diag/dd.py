import runpy,sys,numpy as np,time
f=sys.argv[1]; D=__import__('os').environ['CLS_DIR']+'/'
sys.argv=['x',D+'irish0']; g=runpy.run_path(__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/../offline.py',run_name='x'); globals().update({k:v for k,v in g.items() if not k.startswith('__')})
H=np.loadtxt(D+'irish0_con.txt'); O=np.loadtxt(D+f)
def rnd(c,a):
    r=np.zeros(n); r[ints]=np.floor((1-a)*x0[ints]+a*c[ints]+.5)
    U=(up_l==0)&isint; L=(dn_l==0)&~(up_l==0)&isint
    r[U]=np.ceil(np.maximum(x0,c)[U]-1e-6); r[L]=np.floor(np.minimum(x0,c)[L]+1e-6); return r
def ok(r): return prop(ints,r,lo0.copy(),up0.copy(),isint,R.indptr,R.indices,R.data,M.indptr,M.indices,rlo,rup)
rh=rnd(H,.6129+1e-6); print('H',ok(rh))
for a in (.55,.6,.6129,.63,.65,.7):
    ro=rnd(O,a); 
    if ok(ro)[1]<0: print(a,'pass'); continue
    d=[int(j) for j in np.flatnonzero((ro!=rh)&isint)]
    # ro のうち、最小の列の組を rh の値に替えて通す
    t=time.time()
    def test(sub): r=ro.copy(); r[sub]=rh[sub]; return ok(r)[1]<0
    c=d; k=2
    while len(c)>=2 and time.time()-t<12:
        w=max(1,len(c)//k); done=False
        for i in range(0,len(c),w):
            e=c[:i]+c[i+w:]
            if e and test(e): c=e; k=max(k-1,2); done=True; break
        if not done:
            if w==1: break
            k=min(len(c),2*k)
    print(f,'alpha',a,'fail at',ok(ro),'differ',len(d),'minimal swap',len(c),[(j,int(ro[j]),int(rh[j]),round(O[j],3),round(H[j],3),round(x0[j],3)) for j in c[:14]],flush=True)

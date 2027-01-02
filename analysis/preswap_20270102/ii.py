# ii.py <版> <始め> <数> <スレッド>: 比が 1 からわずかにずれた等式で決まる連続列 (値 1e5 級) の乱数。HiGHS の点と絶対の破れで仕分ける
import sys,os,random
ver,s0,N,th=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]); sys.path.insert(0,ver)
from enomoto_solver import _core
import highspy
def gen(sd):
    r=random.Random(sd); ni=r.randint(2,4); nb=r.randint(1,4); nc=r.randint(1,3); n=ni+nb+nc; W=r.choice([1e4,1e5,1e6]); R=[]
    lo=[0.]*n; up=[W]*ni+[1.]*nb+[1e9]*nc; I=[True]*(ni+nb)+[False]*nc
    for k in range(nc):
        a=[0.]*n; a[ni+nb+k]=-1.
        for j in r.sample(range(ni),r.randint(1,2)): a[j]=float(r.choice([1,1,2,3]))*(1+r.choice([0,1,-1])*r.uniform(1e-11,9e-10))
        for j in range(ni,ni+nb):
            if r.random()<.3: a[j]=float(r.randint(-5,5))
        if k and r.random()<.4: a[ni+nb+k-1]=1.
        R.append((a,0.,0.))
        up[ni+nb+k]=float(r.randint(int(W/2),int(2*W)))
    for _ in range(r.randint(2,5)):
        a=[0.]*n
        for j in range(n):
            if r.random()<.6: a[j]=float(r.randint(-9,9)) if not ni<=j<ni+nb else float(r.randint(-9,9))*r.choice([1,W/10])
        b=float(r.randint(0,int(8*W))); R.append((a,-1e30,b) if r.random()<.8 else (a,-b,1e30))
    c=[float(r.randint(-9,9)) for _ in range(n)]
    for j in range(ni,ni+nb): c[j]*=r.choice([1,W/10])
    return R,c,lo,up,I
def mps(t):
    R,c,lo,up,I=t; L=["NAME x","ROWS"," N o"]
    for i,(a,l,u) in enumerate(R): L.append(f" {'E' if l==u else 'L' if l<-1e29 else 'G'} r{i}")
    L.append("COLUMNS")
    for j in range(len(c)):
        if I[j]: L.append(f" M{j} 'MARKER' 'INTORG'")
        if c[j] or not any(a[j] for a,_,_ in R): L.append(f" x{j} o {c[j]!r}")
        L+= [f" x{j} r{i} {a[j]!r}" for i,(a,_,_) in enumerate(R) if a[j]]
        if I[j]: L.append(f" M{j}e 'MARKER' 'INTEND'")
    L.append("RHS"); L+=[f" R r{i} {(l if l>-1e29 else u)!r}" for i,(a,l,u) in enumerate(R)]
    L.append("BOUNDS")
    for j in range(len(c)): L+=[f" LO B x{j} {lo[j]!r}",f" UP B x{j} {up[j]!r}"]
    return "\n".join(L+["ENDATA",""])
def viol(t,x):
    R,c,lo,up,I=t; from fractions import Fraction as F
    x=[F(round(v)) if i else F(v) for v,i in zip(x,I)]; w=0
    for a,l,u in R:
        s=sum(F(p)*q for p,q in zip(a,x)); w=max(w,float(s-F(u)) if u<1e29 else 0,float(F(l)-s) if l>-1e29 else 0)
    for v,l,u in zip(x,lo,up): w=max(w,float(F(l)-v),float(v-F(u)))
    return w,float(sum(F(p)*q for p,q in zip(c,x)))
if __name__=='__main__':
    bad=0; cnt={}
    for sd in range(s0,s0+N):
        t=gen(sd); m=_core.PyModel(); M=mps(t); m.read_mps(M); q=m.solve(None,False,20.,1e-9,None,th)
        f=f"/dev/shm/ii{os.getpid()}.mps"; open(f,'w').write(M); h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('mip_rel_gap',1e-9); h.setOptionValue('threads',1); h.setOptionValue('time_limit',20.); h.readModel(f); h.run()
        cnt[q['status']]=cnt.get(q['status'],0)+1
        if h.getInfo().primal_solution_status!=2: continue
        w,z=viol(t,list(h.getSolution().col_value))
        if w<=1e-7 and (q['x'] is None and q['status']!='time_limit' or q['x'] is not None and q['status']=='optimal' and q['objective']>z+1e-6*max(1,abs(z))*0.1+1e-4):
            bad+=1; print('bad',sd,q['status'],q['objective'],'HiGHS',z,'破れ',w,flush=True)
    print('計',N,'bad',bad,cnt,flush=True); os._exit(0)

"""map10: (a) x<=u, u<=y (鎖) なら x<=y は余分 (b) 上げて良くなる列を止める行が 1 本だけなら等式にできる (双対)。x <= u の 2 列の行なら x = u とまとめる。変わらなくなるまで"""
from lib import *; import pickle,time,sys
def chain(m,verbose=1):
    A=m['A'].tocsr().tolil(); R=[dict(zip(r,d)) for r,d in zip(A.rows,A.data)]; n=A.shape[1]; c=m['c'].copy(); lb,ub=m['lb'],m['ub']; rl,ru=m['rl'],m['ru']; I=m['I']
    col=[set() for _ in range(n)]
    for i,r in enumerate(R):
        for j in r: col[j].add(i)
    alive=[True]*len(R); gone=np.zeros(n,bool); nd=ne=0
    def le(i):  # a x - a u <= 0 (x <= u) なら (x,u)
        r=R[i]
        if len(r)!=2: return None
        (a,v),(b,w)=r.items()
        if abs(v+w)>1e-12: return None
        if rl[i]==-INF and ru[i]==0: return (a,b) if v>0 else (b,a)
        if ru[i]==INF and rl[i]==0: return (b,a) if v>0 else (a,b)
    for rd in range(50):
        up=collections.defaultdict(dict); ch=0
        for i,r in enumerate(R):
            if alive[i]:
                t=le(i)
                if t:
                    if t[1] in up[t[0]]: alive[i]=False; nd+=1; [col[j].discard(i) for j in r]; ch+=1
                    else: up[t[0]][t[1]]=i
        # (a) 2 段・3 段の鎖
        for x in list(up):
            for y,i in list(up[x].items()):
                if any(y in up.get(u,()) for u in up[x] if u!=y): alive[i]=False; nd+=1; ch+=1; del up[x][y]; [col[j].discard(i) for j in R[i]]
        # (b)
        for x in list(up):
            if gone[x] or I[x] or len(up[x])!=1 or c[x]>0: continue
            (u,i),=up[x].items()
            if gone[u] or not alive[i] or ub[u]>ub[x] or lb[u]<lb[x]: continue
            bl=[k for k in col[x] if k!=i and ((R[k][x]>0 and ru[k]<INF) or (R[k][x]<0 and rl[k]>-INF))]
            if bl: continue
            # x := u
            alive[i]=False; [col[j].discard(i) for j in R[i]]; gone[x]=True; ne+=1; ch+=1; c[u]+=c[x]
            for k in list(col[x]):
                r=R[k]; v=r.pop(x); w=r.get(u,0.)+v; col[u].add(k)
                if abs(w)<1e-12:
                    r.pop(u,None); col[u].discard(k)
                    if not r: alive[k]=False
                else: r[u]=w
            col[x]=set(); up.pop(x,None)
            break_=True
        if not ch: break
    k=[i for i in range(len(R)) if alive[i] and R[i]]; cc=np.where(~gone)[0]; new=-np.ones(n,int); new[cc]=range(len(cc)); r=[];q=[];v=[]
    for a,i in enumerate(k):
        for j,w in R[i].items(): r.append(a);q.append(new[j]);v.append(w)
    h=dict(A=sp.csc_matrix((v,(r,q)),shape=(len(k),len(cc))),c=c[cc],lb=lb[cc],ub=ub[cc],rl=rl[k],ru=ru[k],I=I[cc],cn=[m['cn'][j] for j in cc],rn=[m['rn'][i] for i in k],off=m['off'],sense=m['sense'])
    if verbose: print('余分な行',nd,'まとめた列',ne,'巡',rd+1,stat(h),flush=True)
    return h
if __name__=='__main__':
    m,g=pickle.load(open('map10.pkl','rb')); print('目的の向き',g['sense'],np.unique(np.sign(g['c']))); g=dict(g)
    if g['sense']==highspy.ObjSense.kMaximize: g['c']=-g['c']; g['off']=-g['off']; g['sense']=highspy.ObjSense.kMinimize
    t=time.time(); h=chain(g); print(time.time()-t); k=hpre(h); print('HiGHS の後',stat(k)); k2=chain(k); k3=hpre(k2); print('もう 1 巡',stat(k3),time.time()-t,flush=True); pickle.dump(k3,open('map10_c.pkl','wb')); write(k3,'map10_c.mps'); kinds(k3,10,5)

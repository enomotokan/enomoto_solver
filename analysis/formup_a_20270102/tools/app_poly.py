"""app1-2: w (5 本、和 1) の上の組 g ごとの多面体 P_g = {w: a_g0 w <= a_gk w (全 k)}。空か、箱、対の交わりを調べ、強い形の LP を測る"""
from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/app1-2.pkl','rb')); A=m['A'].tocsr(); N=m['cn']; T0=time.time()
w=[N.index(f'x{i}') for i in range(14584,14589)]; iw={j:k for k,j in enumerate(w)}
score={}; grp={}; diff={}
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e]; V=A.data[s:e]
    if m['rl'][i]==m['ru'][i]==0:
        a=np.zeros(5); v=None
        for j,x in zip(J,V):
            if j in iw: a[iw[j]]=x
            else: v=j; assert x==-1
        score[v]=a
    elif m['rl'][i]==1 and m['ru'][i]==INF: grp[i]=list(J)
    elif m['ru'][i]==1 and m['rl'][i]==-INF and len(J)==3:
        b=J[m['I'][J]][0]; u=[j for j,x in zip(J,V) if x<0][0]; v=[j for j,x in zip(J,V) if x>0 and j!=b][0]; diff[b]=(v,u)
G=[]
for J in grp.values():
    t=[j for j in J if m['c'][j]!=0]; assert len(t)==1; t=t[0]; assert len({diff[j][1] for j in J})==1
    a0=score[diff[t][0]]; D=np.array([a0-score[diff[j][0]] for j in J if j!=t]); D=D[np.abs(D).sum(1)>0]; G.append((t,D,J))
print('組',len(G),'得点の行',len(score))
from scipy.optimize import linprog
def mk(D):
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue('threads',1); h.setOptionValue('presolve','off'); l=highspy.HighsLp()
    M=np.vstack([np.ones(5),D*50]); l.num_col_=5; l.num_row_=len(M); l.col_cost_=np.zeros(5); l.col_lower_=np.zeros(5); l.col_upper_=np.ones(5); l.row_lower_=np.r_[1,np.full(len(D),-INF)]; l.row_upper_=np.r_[1,np.zeros(len(D))]
    S=sp.csc_matrix(M); l.a_matrix_.format_=highspy.MatrixFormat.kColwise; l.a_matrix_.start_=S.indptr; l.a_matrix_.index_=S.indices; l.a_matrix_.value_=S.data; h.passModel(l); return h
box={}; emp=[]; vert={}
for t,D,_ in G:
    h=mk(D); lo=[];hi=[];pts=[]; ok=True
    for e in range(5):
        for s in (1,-1):
            h.changeColsCost(5,np.arange(5,dtype=np.int32),s*np.eye(5)[e]); h.run()
            if h.getModelStatus()!=highspy.HighsModelStatus.kOptimal: ok=False; break
            x=np.array(h.getSolution().col_value); pts.append(x); (lo if s>0 else hi).append(x[e])
        if not ok: break
    if ok: box[t]=(np.array(lo),np.array(hi)); vert[t]=pts
    else: emp.append(t)
print('空の組',len(emp),'残り',len(box),'秒',round(time.time()-T0,1)); print('箱の幅の平均',np.mean([b-a for a,b in box.values()],0),flush=True)
DD={t:D for t,D,_ in G}; K=sorted(box); conf=[]; nb=0; nl=0; nin=0
for a in range(len(K)):
    h=None
    for b in range(a+1,len(K)):
        s,t=K[a],K[b]; l=np.maximum(box[s][0],box[t][0]); u=np.minimum(box[s][1],box[t][1])
        if (l>u+1e-9).any() or l.sum()>1+1e-9 or u.sum()<1-1e-9: conf.append((s,t)); nb+=1; continue
        P=np.array(vert[s]+vert[t])
        if ((P@DD[s].T<=1e-12).all(1)&(P@DD[t].T<=1e-12).all(1)).any(): nin+=1; continue
        nl+=1; h=mk(np.vstack([DD[s],DD[t]])); h.run()
        if h.getModelStatus()==highspy.HighsModelStatus.kInfeasible: conf.append((s,t))
    if time.time()-T0>70: print('打ち切り',a); break
print('対',len(K)*(len(K)-1)//2,'両立しない',len(conf),'箱だけ',nb,'LP',nl,'点で両立',nin,'秒',round(time.time()-T0,1)); pickle.dump((G,w,emp,box,conf),open(f'{W}/w/app_poly.pkl','wb'))
x=np.load(f'{W}/w/app1-2.opt.npy'); print('最適解で 1 の組',sum(x[t]>.5 for t,_,_ in G),'空なのに 1',sum(x[t]>.5 for t in emp),'両立しないのに両方 1',sum(x[a]>.5 and x[b]>.5 for a,b in conf))

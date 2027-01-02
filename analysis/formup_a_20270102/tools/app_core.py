"""app1-2: 補助の 0-1 を落とした小さい問題 (w 5 本 + 組の 0-1) を解き、w を置いて元の問題を埋める"""
from lib import *; import pickle,os,time
W=os.environ['W']; G,w,emp,box,conf=pickle.load(open(f'{W}/w/app_poly.pkl','rb')); m=read(f'{W}/mps/app1-2.mps.gz'); K=sorted(box); DD={t:D for t,D,_ in G}; ng=len(K)
for nm,clq in (('対なし',0),('対あり',1)):
    R=[];C=[];V=[];ru=[];k=0
    for s,t in enumerate(K):
        for d in DD[t]:
            M=d.max()       # 単体の上の最大
            if M<=0: continue
            for e in range(5): R.append(k);C.append(e);V.append(100*d[e])
            R.append(k);C.append(5+s);V.append(100*M);ru.append(100*M);k+=1
    R+=[k]*5;C+=range(5);V+=[1.]*5;ru.append(1.);k+=1; rl=[-INF]*(k-1)+[1.]
    if clq:
        for a,b in conf: R+=[k,k];C+=[5+K.index(a),5+K.index(b)];V+=[1.,1.];rl.append(-INF);ru.append(1.);k+=1
    q=dict(A=sp.csc_matrix((V,(R,C)),shape=(k,5+ng)),c=np.r_[np.zeros(5),-np.ones(ng)],lb=np.zeros(5+ng),ub=np.ones(5+ng),rl=np.array(rl),ru=np.array(ru),I=np.r_[np.zeros(5,bool),np.ones(ng,bool)])
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',25.); h.passModel(toh(q)); t=time.time(); h.run(); i=h.getInfo(); x=np.array(h.getSolution().col_value); print(nm,'LP',lp(q)[0],'解',i.objective_function_value,'下界',i.mip_dual_bound,'ノード',i.mip_node_count,'秒',round(time.time()-t,2),'w',x[:5],flush=True)
f=dict(m); f['lb']=m['lb'].copy();f['ub']=m['ub'].copy(); f['lb'][w]=f['ub'][w]=x[:5]
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',20.); h.passModel(toh(f)); t=time.time(); h.run(); print('w を置いて埋める',h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,round(time.time()-t,2))

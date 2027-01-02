"""道の形の MPS を HiGHS 1T で解き (秒は引数 2)、元の問題の解に戻して確かめる: python3 lot_back.py MPS 秒"""
from lib import *; import pickle,os,sys,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/lotsize.pkl','rb')); K,T=5,120; d=m['rl'][:600].reshape(K,T)
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',float(sys.argv[2])); h.readModel(sys.argv[1]); t=time.time(); h.run(); i=h.getInfo(); print('HiGHS 1T',h.modelStatusToString(h.getModelStatus()),i.objective_function_value,i.mip_dual_bound,i.mip_node_count,round(time.time()-t,1),flush=True)
v=np.array(h.getSolution().col_value); N=h.getLp().col_names_; x=np.zeros(2985)
for n,a in zip(N,v):
    if a<.5: continue
    w,k,p,q=n.split('_'); k,p,q=int(k),int(p),int(q)
    if w=='psi': # p..q-1 を期 q で
        x[k*T+q]+=d[k][p:q].sum()
        for u in range(p,q): x[600+k*(T-1)+u]=d[k][p:u+1].sum()
    else:
        x[k*T+p]+=d[k][p:q+1].sum(); x[1790+k*T+p]=1
        for u in range(p,q): x[1195+k*(T-1)+u]=d[k][u+1:q+1].sum()
x[2390:]=x[600:1195]>0; a=m['A']@x; print('元の問題の破れ',max((m['rl']-a).max(),(a-m['ru']).max(),(x-m['ub']).max(),-x.min()),'目的',m['c']@x+m['off'])

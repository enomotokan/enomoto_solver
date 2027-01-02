"""芯の緩和の最適値が元の最適値に届くか、埋め直せるか (HiGHS 1T): python3 relax_opt.py 問題 秒"""
from lib import *; from core_drop import drop; import os,sys,time
W=os.environ['W']; p,TL=sys.argv[1],float(sys.argv[2]); m=read(f'{W}/all/{p}.mps.gz'); 
if m['sense']!=highspy.ObjSense.kMinimize: m['c']=-m['c'];m['off']=-m['off'];m['sense']=highspy.ObjSense.kMinimize
g=hpre(m); q,S,hit=drop(g,g['I']&(g['c']==0)); k=np.where(~S)[0]
def run(z,tl):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',tl); h.passModel(toh(z)); t=time.time(); h.run(); i=h.getInfo(); return h.modelStatusToString(h.getModelStatus()),i.objective_function_value,i.mip_dual_bound,np.array(h.getSolution().col_value),round(time.time()-t,1)
a=run(q,TL); s=''
if len(a[3]) and abs(a[1])<1e20:
    z=dict(g,lb=g['lb'].copy(),ub=g['ub'].copy()); 
    for v,j in zip(a[3],k):
        if g['I'][j]: z['lb'][j]=z['ub'][j]=round(v)
    b=run(z,15.); s=f'埋め直し {b[0]} {b[1]} {b[4]} 秒'
print(p,'落とす',S.sum(),'/',g['I'].sum(),'緩和',a[0],'解',a[1],'下界',a[2],a[4],'秒',s,flush=True)

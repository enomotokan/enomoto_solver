# HiGHS の部品を 1 つずつ切る (1T、種 1〜3)。リポジトリの根から
import highspy,sys,time
def run(p,**o):
    h=highspy.Highs();h.setOptionValue('output_flag',False);h.setOptionValue('threads',1);h.setOptionValue('time_limit',60.)
    for k,v in o.items(): assert h.setOptionValue(k,v)==highspy.HighsStatus.kOk,(k,v)
    h.readModel(f'.miplib_cache/{p}.mps');t=time.time();h.run();return h.modelStatusToString(h.getModelStatus()),h.getInfo().mip_node_count,round(time.time()-t,2)
A={'既定':{},'解探しなし':dict(mip_heuristic_effort=0.),'再スタートなし':dict(mip_allow_restart=False),'対称なし':dict(mip_detect_symmetry=False),'前処理なし':dict(presolve='off'),'FJなし':dict(mip_heuristic_run_feasibility_jump=False),'解探し・再スタートなし':dict(mip_heuristic_effort=0.,mip_allow_restart=False),'衝突なし(pool)':dict(mip_pool_soft_limit=1)}
for p in('neos859080','stein45inf'):
    for n,o in A.items():
        print(p,n,[run(p,random_seed=s,**o)[1:] if (r:=1) else 0 for s in(1,2,3)],flush=True)

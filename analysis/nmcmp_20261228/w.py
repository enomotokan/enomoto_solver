import sys,json,time,os
kind,mps,tl,th=sys.argv[1],sys.argv[2],float(sys.argv[3]),int(sys.argv[4])
if kind=='ours':
    sys.path.insert(0,'/home/user/enomoto_solver/scripts'); from pathlib import Path
    from run_miplib_benchmark import _read_our_model_compat; from enomoto_solver import benchmark_highs as bh
    m,_,_,_=_read_our_model_compat(bh,Path(mps)); t=time.perf_counter(); r=m.solve(None,False,tl,None,None,th); t=time.perf_counter()-t
    print(json.dumps(dict(status=r['status'],obj=r['objective'],bound=r['best_bound'],nodes=r['nodes'],time=t)))
else:
    import highspy; h=highspy.Highs(); o=h.setOptionValue; o('output_flag',False); o('threads',th); o('parallel','on' if th>1 else 'off'); o('mip_rel_gap',1e-4); o('mip_abs_gap',1e-6); o('time_limit',tl); h.readModel(mps); t=time.perf_counter(); h.run(); t=time.perf_counter()-t; i=h.getInfo()
    print(json.dumps(dict(status=h.modelStatusToString(h.getModelStatus()),obj=i.objective_function_value,bound=i.mip_dual_bound,nodes=i.mip_node_count,time=t)))

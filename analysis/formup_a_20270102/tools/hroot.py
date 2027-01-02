"""HiGHS 1T の根の終わりの下界と、短い木の下界 (当たり付け): python3 hroot.py 秒 札=MPS ..."""
import highspy,sys,time
for a in sys.argv[2:]:
    t,f=a.split('=',1)
    for nm,o in (('根',{'mip_max_nodes':1}),('木',{})):
        h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',float(sys.argv[1])); [h.setOptionValue(k,v) for k,v in o.items()]; h.readModel(f); s=time.time(); h.run(); i=h.getInfo(); print(t,nm,h.modelStatusToString(h.getModelStatus()),'下界',round(i.mip_dual_bound,3),'解',i.objective_function_value,'ノード',i.mip_node_count,round(time.time()-s,1),flush=True)

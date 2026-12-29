import sys,time
from mlib import *
for f in sys.argv[1:]:
    h=load(f); h.setOptionValue('threads',1); h.setOptionValue('time_limit',40.0); h.setOptionValue('objective_bound',-34.75); t=time.time(); h.run(); i=h.getInfo(); print(f.split('/')[-1],h.modelStatusToString(h.getModelStatus()),i.objective_function_value,i.mip_dual_bound,i.mip_node_count,round(time.time()-t,1),flush=True)

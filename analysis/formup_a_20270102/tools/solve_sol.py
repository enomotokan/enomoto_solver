import highspy,sys,time,numpy as np
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',4); h.setOptionValue('time_limit',60.); h.readModel(sys.argv[1]); t=time.time(); h.run(); i=h.getInfo(); print('HiGHS 4T',h.modelStatusToString(h.getModelStatus()),i.objective_function_value,i.mip_dual_bound,i.mip_node_count,round(time.time()-t,1))

import subprocess,json,re
import highspy,sys,os
h=highspy.Highs();h.setOptionValue('output_flag',False);h.readModel('/home/user/bp_mps/bp59.mps');h.setOptionValue('time_limit',120.);h.setOptionValue('threads',1);h.run()
s=h.getSolution().col_value;lp=h.getLp()
import numpy as np
x=np.round(s);A=lp.a_matrix_;ac=np.zeros(lp.num_row_)
for j in range(lp.num_col_):
    for k in range(A.start_[j],A.start_[j+1]): ac[A.index_[k]]+=A.value_[k]*x[j]
v=max(max(np.max(np.array(lp.row_lower_)-ac),np.max(ac-np.array(lp.row_upper_))),0)
print('HiGHS',h.getInfo().objective_function_value,'rounded obj',np.dot(lp.col_cost_,x),'viol',v,'intgap',np.max(abs(x-s)))
np.save(sys.argv[1],x)

import sys
from mlib import *
p,out=sys.argv[1:3]; h=load(p); h.setOptionValue('threads',1); h.presolve(); q=h.getPresolvedLp(); g=highspy.Highs(); g.setOptionValue('output_flag',False); g.passModel(q); g.writeModel(out); print(p,q.num_row_,q.num_col_,'offset',q.offset_)

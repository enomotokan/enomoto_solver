"""HiGHS で見つけた実行可能解を全部 (改善のたびに) 保存: python3 feas.py MPS 秒 出力の頭"""
from lib import *
import sys
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',float(sys.argv[2])); h.readModel(sys.argv[1]); S=[]
h.cbMipImprovingSolution.subscribe(lambda e:S.append(np.array(e.data_out.mip_solution)))
h.run(); S.append(np.array(h.getSolution().col_value)); [np.save(f'{sys.argv[3]}.{i}.npy',x) for i,x in enumerate(S[-4:])]; print(sys.argv[1],'解',len(S),'目的',h.getInfo().objective_function_value)

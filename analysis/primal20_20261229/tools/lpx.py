"""根の LP の解 (HiGHS の双対単体法、元の問題): lpx.py 問題 → lp/問題.npz (x, 被約費用, 値, 秒)"""
import sys,time,numpy as np,highspy
p=sys.argv[1]; h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.readModel(f"/home/user/p20/mps/{p}.mps.gz")
h.setOptionValue("solve_relaxation",True); h.setOptionValue("time_limit",400.0); t=time.time(); h.run(); s=h.getSolution()
np.savez(f"/home/user/p20/lp/{p}.npz",x=np.array(s.col_value),d=np.array(s.col_dual),obj=h.getInfo().objective_function_value,t=time.time()-t)
print(p,h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,round(time.time()-t,1),flush=True)

import sys,time; sys.path.insert(0,'/home/user/enomoto_solver/analysis/userfuzz_20261228')
import run; from gen import gen; run.TL=float(sys.argv[3]); t=time.time(); r=run.ours(gen(int(sys.argv[1])),int(sys.argv[2])); print('RES',r[0],r[1],round(time.time()-t,2))

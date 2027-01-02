from lib import *; import pickle,time,sys
q=pickle.load(open('turama_f.pkl','rb')); t=time.time()
if sys.argv[1]=='lp': print('LP',lp(q,tl=100.)[:2],time.time()-t)
else:
    h=hpre(q,offrules=int(sys.argv[2]),threads=1,time_limit=90.); print('HiGHS の後 off',sys.argv[2],stat(h),time.time()-t,flush=True); pickle.dump(h,open(f'turama_fh{sys.argv[2]}.pkl','wb')); kinds(h,14,6)

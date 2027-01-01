from clqact2 import *; import pickle,time
m,g=pickle.load(open('neos-3216931-puriri.pkl','rb')); t=time.time(); x=None
q=g
for r in range(3):
    q=run(q); print('LP',lp(q)[:2],round(time.time()-t,1),flush=True)
    h=hpre(q); print('HiGHS の後',stat(h),'LP',lp(h)[:2],round(time.time()-t,1),flush=True); q=h
pickle.dump(h,open('puriri_a.pkl','wb')); kinds(h,16,5)

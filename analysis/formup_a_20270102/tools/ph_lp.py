from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/physiciansched3-3.pkl','rb')); t=time.time(); r=lp(m,tl=900); print(r[:2],time.time()-t,flush=True); np.save(f'{W}/w/ph_lp.npy',r[2]); np.save(f'{W}/w/ph_y.npy',r[4])

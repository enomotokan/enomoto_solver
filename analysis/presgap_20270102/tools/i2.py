from lib import *; import pickle
q=read('ti2_g.mps'); h=hpre(q); print('合同 + HiGHS',stat(h),'LP',lp(h)[:2]); kinds(h,40,7); pickle.dump(h,open('ti2_gh.pkl','wb')); write(h,'ti2_gh.mps')
print('費用の列',[(h['cn'][j],h['lb'][j],h['ub'][j]) for j in np.where(h['c'])[0]])

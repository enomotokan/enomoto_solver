"""physiciansched3-3: HiGHS の前処理の後の LP を内点法 (切り替えなし) で解き、元の列へ戻した点を残す"""
from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/physiciansched3-3.pkl','rb')); t=time.time()
h=highspy.Highs(); [h.setOptionValue(k,v) for k,v in dict(output_flag=True,threads=1,solver='ipm',run_crossover='off',time_limit=1500.,log_file=f'{W}/w/ph_ipm.log').items()]
q=dict(m,I=np.zeros(len(m['c']),bool)); h.passModel(toh(q)); h.run(); print(h.getInfo().objective_function_value,h.modelStatusToString(h.getModelStatus()),time.time()-t); np.save(f'{W}/w/ph_ipm.npy',np.array(h.getSolution().col_value))

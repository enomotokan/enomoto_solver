"""全体の LP (HiGHS の前処理の後) で、目的にある 0-1 を 1 本ずつ 1 に置いて実行不能かを見る (温め直しの双対単体法)"""
from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/app1-2.pkl','rb')); G,w,emp,box,conf=pickle.load(open(f'{W}/w/app_poly.pkl','rb')); E={m['cn'][j] for j in emp}
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('presolve','off'); q=dict(g); q['I']=np.zeros(len(g['c']),bool); h.passModel(toh(q)); h.run(); it0=h.getInfo().simplex_iteration_count; print('根',h.getInfo().objective_function_value,it0); B=h.getBasis(); t=time.time(); it=0; f=[]; N=[j for j in range(len(g['c'])) if g['c'][j]!=0 and g['I'][j]]
for j in N:
    h.changeColBounds(int(j),1.,1.); h.setBasis(B); h.run(); it+=h.getInfo().simplex_iteration_count; s=h.getModelStatus()
    if s==highspy.HighsModelStatus.kInfeasible: f.append(g['cn'][j])
    h.changeColBounds(int(j),0.,1.)
    if time.time()-t>75: print('打ち切り',j); break
print('試した',len(N),'実行不能',len(f),'空の組と一致',len(E&set(f)),'空でないのに',len(set(f)-E),'反復',it,'秒',round(time.time()-t,1))

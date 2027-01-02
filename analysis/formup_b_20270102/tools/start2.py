"""写しの形で 71820 以下の解を、公開解からのずれ (0-1 の数) を最小にして探す → tr2.X.start"""
from lib import *; import fam
p='traininstance2'; m=read(f'../mps/{p}.mps.gz'); x=fam.solution(p,m); v=dict(zip(m['cn'],x)); q=read('tr2.X.mps'); z=dict(q); c=np.zeros(len(q['c'])); off=0.
for j,nm in enumerate(q['cn']):
    if q['I'][j] and q['ub'][j]==1 and q['lb'][j]==0 and nm in v: c[j]=1. if round(v[nm])==0 else -1.; off+=round(v[nm])
z['c']=c; z['off']=off; n=len(c); z['A']=sp.vstack([q['A'],sp.csr_matrix(q['c'])]).tocsc(); z['rl']=np.r_[q['rl'],-INF]; z['ru']=np.r_[q['ru'],71820-q['off']]; z['rn']=q['rn']+['obj']
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',80.); h.passModel(toh(z)); h.run(); y=np.array(h.getSolution().col_value); print(h.modelStatusToString(h.getModelStatus()),'ずれ',h.getInfo().objective_function_value)
if h.getInfo().primal_solution_status==2:
    y[q['I']]=np.round(y[q['I']]); f=dict(q); f['lb']=np.where(q['I'],y,q['lb']); f['ub']=np.where(q['I'],y,q['ub']); r=lp(f); print('目的',r[:2]); y=r[2]; open('tr2.X.start','w').write('\n'.join(repr(float(a)) for a in y)+'\n')

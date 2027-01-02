from lib import *; import pickle,json
from d7 import sig
q,t=pickle.load(open('doon_t.pkl','rb')); Z=json.load(open('st.json')); t['ub'][Z]=0
g=hpre(t); print('射影+必ず0',stat(g),'LP',lp(g)[:2],'0cost',(g['c']==0).sum(),g['c'].max()); kinds(g,14); pickle.dump(g,open('doon_tz.pkl','wb')); write(g,'doon_tz.mps')
h=pickle.load(open('doon_h.pkl','rb')); N={n:i for i,n in enumerate(h['cn'])}; h['ub'][[N[t['cn'][j]] for j in Z]]=0
g=hpre(h); print('固定だけ (射影なし)',stat(g),'LP',lp(g)[:2]); kinds(g,14); pickle.dump(g,open('doon_z.pkl','wb')); write(g,'doon_z.mps')

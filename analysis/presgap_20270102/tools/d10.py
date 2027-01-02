from lib import *; import pickle,json,sys
Z=json.load(open('sh.json')); w=sys.argv[1]
q=pickle.load(open({'clq':'doon_clq.pkl','thr':'doon_t.pkl','sum':'doon_sum.pkl'}[w],'rb')); q=q if w=='clq' else q[0]
q['ub'][Z]=0; g=hpre(q,threads=1); print(w,'+304',stat(g),'LP',lp(g)[:2],'0cost',(g['c']==0).sum(),flush=True); pickle.dump(g,open(f'doon_{w}304.pkl','wb')); kinds(g,12,3)

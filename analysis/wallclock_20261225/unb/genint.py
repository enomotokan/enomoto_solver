import sys,os
sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb
from pathlib import Path
import highspy,numpy as np
W=sys.argv[1]
for p in open(W+'/n_all'):
    p=p.strip()
    if not p: continue
    c=Path('.miplib_cache')/(p+'.mps'); own=not c.exists(); m=rb.fetch(p,Path(W+'/shlog/mps') if own else Path('.miplib_cache'))
    h=highspy.Highs(); h.setOptionValue('output_flag',False); s=h.readModel(str(m)); lp=h.getLp()
    if own: m.unlink()
    it=np.array([int(x)!=0 for x in lp.integrality_],bool) if len(lp.integrality_) else np.zeros(lp.num_col_,bool)
    lo,up=np.array(lp.col_lower_),np.array(lp.col_upper_)
    n=int((it&(up-lo>1.5)).sum())
    print(p,n,str(s).split('.')[-1],flush=True)

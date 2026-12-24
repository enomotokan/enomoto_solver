"""前処理後 (HiGHS 1.16.1) の構造を数える: python3 scan.py <問題名>。1 行の JSON を出す"""
import sys,os,json,gzip,urllib.request
sys.path.insert(0,'/home/user/enomoto_solver/scripts')
from pathlib import Path
name=sys.argv[1]; C=Path('/home/user/enomoto_solver/.miplib_cache'); f=C/f'{name}.mps'
out=dict(p=name)
try:
    if not f.exists():
        r=urllib.request.Request(f'https://miplib.zib.de/WebData/instances/{name}.mps.gz',method='HEAD')
        with urllib.request.urlopen(r,timeout=30) as h: sz=int(h.headers.get('Content-Length',0))
        out['gz']=sz
        if sz>4_000_000: out['skip']='large'; print(json.dumps(out)); sys.exit()
        import run_miplib_benchmark as b; b.fetch(name,C)
    import highspy, numpy as np
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',40.0)
    h.readModel(str(f)); h.presolve(); lp=h.getPresolvedLp(); n,m=lp.num_col_,lp.num_row_
    if n==0: out['skip']='empty'; print(json.dumps(out)); sys.exit()
    A=lp.a_matrix_; st=np.array(A.start_); ix=np.array(A.index_); it=np.array([int(x)==1 for x in lp.integrality_]) if len(lp.integrality_) else np.zeros(n,bool)
    if 'Row' in str(A.format_):
        ri=np.repeat(np.arange(m),np.diff(st)); ci=ix
    else: ci=np.repeat(np.arange(n),np.diff(st)); ri=ix
    c=~it[ci]; nc=np.bincount(ri[c],minlength=m); ni=np.bincount(ri[~c],minlength=m)
    cc=np.bincount(ci[c],minlength=n)[~it]
    out.update(n=n,m=m,cont=int((~it).sum()),mixrow=float(((nc>0)&(ni>0)).mean()) if m else 0,deg_med=float(np.median(cc)) if len(cc) else 0,deg_mean=float(cc.mean()) if len(cc) else 0,deg_max=int(cc.max()) if len(cc) else 0)
except SystemExit: raise
except Exception as e: out['skip']=str(e)[:80]
print(json.dumps(out))

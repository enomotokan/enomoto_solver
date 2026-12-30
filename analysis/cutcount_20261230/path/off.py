"""PATHCMP_S=<hsrc の親> python3 off.py 点の置き場… : HiGHS の被覆 (c)・被覆の負の効き目でしきいを下げる所 (r・n)・係数の締め (t)・δ の最大+1 (m) と 1 (1) を 1 つずつ止めて、上乗せを比べる (要 highs_off.patch)。"""
import os, subprocess, sys
from analyze import *
S=os.environ['PATHCMP_S']  # hsrc/ (drv と alt/libhighs) の親
def go(d,st='b0'):
    f=Path(d)/st; rd=read_lp(f.with_suffix('.lp')); base=[]
    for l in open(f.with_suffix('.ours')):
        if l[0]=='K' and l.split(None,2)[1] in ('99','100','110'): k=parse_cut(l.split()); base.append((k[5],k[6],k[7]))
    h=model(rd); h.run(); z0=h.getInfo().objective_function_value; bs=h.getBasis(); b0=bound(h,base)[0]; r=[f'{Path(d).name[:-2]:22s} 基準 {b0-z0:.4g}']
    for v in ['','c','r','n','t','m','1','m1']:
        o=f'{S}/off_{os.getpid()}.highs'; subprocess.run([S+'/hsrc/drv'],env=dict(os.environ,HIGHS_PATHCMP_IN=str(f)+'.lp',HIGHS_PATHCMP_OUT=o,PATHCMP_OFF=v,LD_LIBRARY_PATH=S+'/hsrc/alt',LD_PRELOAD=S+'/hsrc/alt/libhighs.so.1'),stderr=subprocess.DEVNULL)
        K=[k for k in (parse_cut(l.split()) for l in open(o) if l[0]=='K') if k[0]==1 and k[1]==0]; h.setBasis(bs)
        r.append(f"{v or '全部'} {bound(h,base+[(k[5],k[6],k[7]) for k in K])[0]-b0:.4g}({len(K)})")
    print('  '.join(r),flush=True)
for d in sys.argv[1:]: go(d)

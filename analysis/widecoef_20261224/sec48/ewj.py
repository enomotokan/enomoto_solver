"""ewj.py 種...: small の種で、比べ先 (x0・HiGHS) の整数の組が緩めなしで (有理数で) 当方の「最適」の値より相対 1e-6 を越えて良ければ「誤答」"""
import sys; seeds=list(map(int,sys.argv[1:])); sys.argv=['x']; sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
from ewlib import *
for s in seeds:
    lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; p=(lo,up,it,c,list(zip(rows,rl,ru))); hx=gs['highs'](lp,True)[2]
    e={**{q:v for q,v in os.environ.items() if not q.startswith('ENOMOTO_') or q.startswith('ENOMOTO_T_')},'ENOMOTO_MIP_THREADS':'1','OPENBLAS_NUM_THREADS':'1','ENOMOTO_MIP_REL_GAP':'1e-9'}
    o=subprocess.run([sys.executable,R+'analysis/midfuzz_20261225/wone2.py','small',str(s)],env=e,capture_output=True,text=True,cwd='/'); q=json.loads([l for l in o.stdout.splitlines() if l.startswith('{')][-1])
    z=q['obj']; f={n:fix(p,x,F(0)) for n,x in(('x0',x0),('highs',hx)) if x}; best=min([v for v in f.values() if isinstance(v,float)] or [inf])
    me=fix(p,q['x'],F(0)) if q['x'] else None; bad=q['status']=='optimal' and best<z-1e-6*max(1,abs(z))
    same=isinstance(me,float) and me<z-1e-6*max(1,abs(z))
    print(s,'誤答' if bad and not same else '組は同じか良い・連続列が最適でない' if bad else 'よい',q['status'],repr(z),'比べ先の厳密',f,'当方の組の厳密',me,flush=True)

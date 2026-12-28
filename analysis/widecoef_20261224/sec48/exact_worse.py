"""exact_worse.py 種類:種...: 比べ先 (small は x0 と HiGHS、wide は HiGHS 2 通り) と当方 (1T・4T) の整数の組を固定し、残りの LP を有理数で解く。
行の緩めは絶対値で 0・1e-9・1e-6 の 3 段 (約束の幅は 1e-6 + 8ε Σ|a x|)。比べ先の点そのものの行の破れの最大も有理数で出す"""
import json,os,subprocess,sys
from fractions import Fraction as F
R='/home/user/enomoto_solver/'; sys.path[:0]=[R+'analysis/midfuzz_20261225',R+'analysis/widecoef_20261224/exact032']
import exbb, wclass
Q=R+'analysis/highsfix_20261211/fuzz_smallcoef.py'; gs={'__name__':'x','__file__':Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0],Q,'exec'),gs)
inf=float('inf')
def fix(p,x,e):
    lo,up,it,c,rows=p
    if any(i and not (a<=round(v)<=b) for v,i,a,b in zip(x,it,lo,up)): return 'int'
    L=[F(round(v)) if i else F(a) for v,i,a in zip(x,it,lo)]; U=[F(round(v)) if i else F(b) for v,i,b in zip(x,it,up)]; A,B=[],[]
    for r,l,u in rows:
        d={}
        for j,v in r: d[j]=d.get(j,F(0))+F(v)
        if u<inf: A.append(d); B.append(F(u)+e)
        if l>-inf: A.append({j:-v for j,v in d.items()}); B.append(e-F(l))
    r=exbb.lp(L,U,[F(v) for v in c],A,B); return None if r is None else float(r[0])
def viol(p,x):
    m=0.0
    for r,l,u in p[4]:
        a=sum(F(v)*F(x[j]) for j,v in r); m=max(m,float(max(F(l)-a if l>-inf else F(0),a-F(u) if u<inf else F(0))))
    return m
def main():
  for a in sys.argv[1:]:
    k,s=a.split(':'); s=int(s); pts={}
    if k=='small':
        lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; p=(lo,up,it,c,list(zip(rows,rl,ru))); pts['x0']=x0
        hx=gs['highs'](lp,True)[2]
        if hx: pts['highs']=hx
    else:
        p=wclass.g['gen'](s,True)
        for n,st in(('highs',False),('strict',True)):
            x=wclass.hx(p,st)
            if x: pts[n]=x
    for t in('1','4'):
        e={**{q:v for q,v in os.environ.items() if not q.startswith('ENOMOTO_')},'ENOMOTO_MIP_THREADS':t,'OPENBLAS_NUM_THREADS':'1'}
        if k=='small': e['ENOMOTO_MIP_REL_GAP']='1e-9'
        o=subprocess.run([sys.executable,R+'analysis/midfuzz_20261225/wone2.py',k,str(s)],env=e,capture_output=True,text=True,cwd='/')
        q=json.loads([l for l in o.stdout.splitlines() if l.startswith('{')][-1])
        if q['x']: pts['当方'+t+'T '+q['status']]=q['x']
    print('##',k,s)
    for n,x in pts.items():
        ob=sum(a*b for a,b in zip(p[3],x)); print(f'  {n:18s} 値 {ob:.10g} 行の破れ {viol(p,x):.2e} | 組の厳密な LP: 緩め 0 {fix(p,x,F(0))} / 1e-9 {fix(p,x,F(1,10**9))} / 1e-6 {fix(p,x,F(1,10**6))}',flush=True)
main()

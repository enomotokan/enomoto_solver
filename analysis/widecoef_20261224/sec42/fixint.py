"""fixint.py 種…: HiGHS と当方の整数の組を固定し、残りの連続列を有理数で厳密に解く (緩め 0 / 1e-9 / 1e-9 相対 / 1e-6)"""
import sys,os; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032']; sys.setrecursionlimit(99999)
from fractions import Fraction as F
import exbb, highspy
Q='/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read(),Q,'exec'),g)
inf=float('inf')
def hs(p,pre):
    lo,up,it,c,R=p; h=highspy.Highs(); h.silent(); 
    for a,b in zip(lo,up): h.addVar(a,b)
    for j,v in enumerate(c): h.changeColCost(j,v)
    for j,i in enumerate(it):
        if i: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    for r,a,b in R: h.addRow(a,b,len(r),[j for j,v in r],[v for j,v in r])
    h.setOptionValue('presolve','on' if pre else 'off'); h.setOptionValue('time_limit',30.0); h.setOptionValue('mip_rel_gap',0.0); h.run(); return list(h.getSolution().col_value), h.getInfo().objective_function_value
for s in map(int,sys.argv[1:]):
    p=g['gen'](s,True); lo,up,it,c,R=p; rows=[r for r,a,b in R]; l=[a for r,a,b in R]; u=[b for r,a,b in R]; seen=set()
    r=g['ours'](p); C=[('当方',r[2],r[1])]
    for q in (0,1): x,z=hs(p,q); C.append((f'HiGHS{q}',x,z))
    mag=lambda i: max([abs(F(q)) for q in (l[i],u[i]) if abs(q)<inf]+[F(1)])
    for nm,x,z in C:
        if x is None: continue
        k=tuple(round(v) for v,i in zip(x,it) if i)
        print(s,nm,z,'(同じ組)' if k in seen else '',flush=True)
        if k in seen: continue
        seen.add(k); l2=[round(v) if i else a for v,i,a in zip(x,it,lo)]; u2=[round(v) if i else a for v,i,a in zip(x,it,up)]
        if any(i and not a<=round(v)<=b for v,i,a,b in zip(x,it,lo,up)): print('   組が境界の外'); continue
        o=[]
        for en,e in (('0',lambda i:F(0)),('1e-9',lambda i:F(1,10**9)),('1e-9相対',lambda i:mag(i)/10**9),('1e-6',lambda i:F(1,10**6))):
            try: r=exbb.solve((l2,u2,c,it,rows,l,u),e,40,[]); o.append(f'{en}: {r[0]} '+('なし' if r[1] is None else '%.12g'%float(r[1])))
            except Exception as ex: o.append(f'{en}: 例外 {ex!r}'[:60])
        print('   ',' | '.join(o),flush=True)

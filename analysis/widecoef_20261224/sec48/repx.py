"""repx.py 種の始め 種の数 回数 : fuzz_smallcoef の各種を同じプロセスで回数だけ 4T で解き、誤答を有理数で判定する (4 本同時に回すこと)。
比べ先は、作った点・HiGHS の点・くり返しで返った全部の点の整数の組を、行の緩め 0 で厳密に解いた最適の一番良いもの。
BAD: 「最適」の値がそれより悪い / 「実行不能」なのに緩め 0 の解がある。VIO: 返した点が行を契約の幅 1e-6 + 8eps sum|ax| より大きく破る。
比べ先を行を破る点 (HiGHS の -0.1 など) の値にしないので、許容の境目は BAD に数えない。FLIP: 値や状態がくり返しで変わった種 (参考)"""
import sys,os,json; s0,K,N=map(int,sys.argv[1:4]); sys.argv=['x']; os.environ['ENOMOTO_MIP_REL_GAP']='1e-9'; os.environ.setdefault('ENOMOTO_MIP_THREADS','4')
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ewlib import *
from fractions import Fraction as Q
from collections import Counter
J=[]
for s in range(s0,s0+K):
    lp,x0=gs['gen'](s,True); hx=gs['highs'](lp,True)[2]; J.append((s,lp,[x for x in (x0,hx) if x]))
def ratio(lp,x):
    w=0.0
    for row,a,b in zip(*lp[4:7]):
        v=sum(Q(t)*Q(x[j]) for j,t in row); m=float(sum(abs(Q(t)*Q(x[j])) for j,t in row))
        d=float(max(Q(a)-v if a>-1e300 else Q(0),v-Q(b) if b<1e300 else Q(0),Q(0))); w=max(w,d/(1e-6+8*2.220446049250313e-16*m))
    return w
T=Counter()
for s,lp,ref in J:
    lo,up,c,it,rows,rl,ru=lp; p=(lo,up,it,c,list(zip(rows,rl,ru))); I=[j for j in range(len(c)) if it[j]]; A=Counter(); P={}; vio=0.0
    for _ in range(N):
        st,v,x=gs['ours'](lp,5.0); k=(st,v if v is None else float(f'{v:.9g}')); A[k]+=1
        if x and k not in P: P[k]=x; vio=max(vio,ratio(lp,x) if st=='optimal' else 0)
    T['種']+=1; T['解']+=N; T['結論なし']+=sum(n for (st,_),n in A.items() if st!='optimal' and st!='infeasible')
    if vio>1: T['VIO']+=1; print(json.dumps(dict(kind='VIO',seed=s,ratio=vio)),flush=True)
    if len(A)>1: T['FLIP']+=1
    vs=[v for (st,v) in A if st=='optimal']; hv=sum(a*b for a,b in zip(c,ref[-1]))
    # 値がそろい、比べ先の点の値より悪くもなければ、厳密な計算はいらない
    if len(A)==1 and vs and vs[0]<=min(sum(a*b for a,b in zip(c,x)) for x in ref)+1e-7*(1+abs(hv)): continue
    sets={tuple(round(x[j]) for j in I) for x in ref+list(P.values())}; z=None
    for t in sets:
        y=list(ref[0])
        for j,v in zip(I,t): y[j]=float(v)
        e=fix(p,y,F(0))
        if isinstance(e,float) and (z is None or e<z): z=e
    if z is None: continue
    bad={f'{st} {v}':n for (st,v),n in A.items() if st=='infeasible' or (st=='optimal' and v>z+1e-6*(1+abs(z)))}
    if bad: T['BAD']+=1; print(json.dumps(dict(kind='BAD',seed=s,exact=z,bad=bad,all={f'{a} {b}':n for (a,b),n in A.items()}),ensure_ascii=False),flush=True)
print(json.dumps(dict(kind='summary',s0=s0,**T),ensure_ascii=False),flush=True)

"""mip_fuzz_repeat.py 組 [種の数 40] [回数 30] [種の始め]: fuzz_smallcoef の各種を同じプロセスで回数だけ解き、まれな誤答を有理数の判定で拾う。
4T で 1 回ずつ解く fuzz では、割合の小さい誤答が見えない。台が混むほど出やすいので 4 組 (0〜3) を同時に回す (scripts/fuzz_all.sh)。種の始めを書かなければ日ごとにずらす。
比べ先は、作った点・HiGHS の点・くり返しで返った全部の点の整数の組を、行の緩め 0 で厳密に解いた最適の一番良いもの。
BAD: 「最適」の値がそれより悪い / 「実行不能」なのに緩め 0 の解がある (あれば終わりの符号が 1)。VIO: 返した点が行を契約の幅 1e-6 + 8eps sum|ax| より大きく破る。
比べ先を行を破る点の値にしないので、許容の境目は BAD に数えない。FLIP: 値や状態がくり返しで変わった種 (参考)。analysis/widecoef_20261224 の 70 節"""
import json,os,sys,time
from collections import Counter
from fractions import Fraction as F
a=list(map(int,sys.argv[1:])); g=a[0]; K=a[1] if len(a)>1 else 40; N=a[2] if len(a)>2 else 30
s0=(a[3] if len(a)>3 else 20000000+int(time.time()//86400)%10000*4*K)+g*K; sys.argv=['x']
os.environ['ENOMOTO_MIP_REL_GAP']='1e-9'; os.environ.setdefault('ENOMOTO_MIP_THREADS','4')
R=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..',''); sys.path.insert(0,R+'analysis/widecoef_20261224/exact032'); import exbb
Z=R+'analysis/highsfix_20261211/fuzz_smallcoef.py'; gs={'__name__':'x','__file__':Z}; exec(compile(open(Z).read().split('\nif len(sys.argv) > 3:')[0],Z,'exec'),gs)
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
J=[]
for s in range(s0,s0+K):
    lp,x0=gs['gen'](s,True); hx=gs['highs'](lp,True)[2]; J.append((s,lp,[x for x in (x0,hx) if x]))
def ratio(lp,x):
    w=0.0
    for row,a,b in zip(*lp[4:7]):
        v=sum(F(t)*F(x[j]) for j,t in row); m=float(sum(abs(F(t)*F(x[j])) for j,t in row))
        d=float(max(F(a)-v if a>-1e300 else F(0),v-F(b) if b<1e300 else F(0),F(0))); w=max(w,d/(1e-6+8*2.220446049250313e-16*m))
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
sys.exit(1 if T['BAD'] else 0)

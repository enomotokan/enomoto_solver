"""大きい係数 (1e4〜1e7) の固定列・切り替えの行と、小さい係数を通してつながる小さい LP の乱数生成。HiGHS (許容 1e-9) と比べ、食い違いは有理数で解いて決める:
python3 lpfuzz.py 件数 始め スレッド"""
import sys,os,random; R='/home/user/enomoto_solver/'; sys.path[:0]=[R+'analysis/widecoef_20261224/exact032']; import exbb,highspy
from fractions import Fraction as F
from enomoto_solver import Model
inf=float('inf')
def gen(sd):
    g=random.Random(sd); lo=[];up=[];c=[];rows=[];l=[];u=[]
    def var(a,b,k=0.0): lo.append(a);up.append(b);c.append(k); return len(lo)-1
    def row(r,a,b): rows.append(r);l.append(a);u.append(b)
    M=10.0**g.randint(4,7); mag=lambda: 10**g.uniform(-3,3) if g.random()<0.6 else 1.0
    nx=g.randint(1,3); T=g.randint(1,4); K=2; w=lambda t: round(g.uniform(-t,t),4)
    free=lambda: (-inf,inf) if g.random()<0.7 else (round(-g.uniform(1,50),2),round(g.uniform(1,50),2))
    X=[]
    for i in range(nx): v=var(-inf,inf); row([(v,1.0)],*[w(3)]*2); X.append(v)
    for t in range(T):
        on=g.randrange(K); W=[var(float(k==on),float(k==on),0.0) for k in range(K)]; N=[]; uu=var(0.0,1.0,w(1) if g.random()<0.5 else 0.0)
        for i in range(nx):
            x=var(*free(),round(w(2)*mag(),4) if g.random()<0.6 else 0.0); vs=[var(-inf,inf) for _ in range(K)]; N.append(x)
            row([(x,1.0)]+[(v,-1.0) for v in vs]+([(uu,-round(w(1)*mag(),4))] if g.random()<0.7 else []),0.0,0.0)
            for k in range(K):
                row([(vs[k],1.0),(W[k],-M)],-inf,0.0); row([(vs[k],1.0),(W[k],M)],0.0,inf)
                f=[(vs[k],1.0)]+[(X[j],-round(w(1.2),3)) for j in range(nx) if g.random()<0.8]; b=round(w(2)*mag(),4) if g.random()<0.7 else 0.0
                row(f+[(W[k],M)],-inf,b+M); row(f+[(W[k],-M)],b-M,inf)
        X=N
    for j in X:
        if c[j]==0: c[j]=round(w(2)*mag(),4)
    rows=[[(j,v) for j,v in r if v] for r in rows]
    return lo,up,c,rows,l,u
def ours(L,t):
    lo,up,c,rows,l,u=L; m=Model(); x=[m.add_variable(float,a,b) for a,b in zip(lo,up)]; m.set_objective(sum(v*y for v,y in zip(c,x)))
    for r,a,b in zip(rows,l,u):
        e=sum(v*x[j] for j,v in r); m.add_constraint(e==a if a==b else (e>=a if a>-inf else e<=b))
    s=m.solve(log=False,threads=t); return s.status,s.objective
def hi(L):
    lo,up,c,rows,l,u=L; h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('primal_feasibility_tolerance',1e-9); h.setOptionValue('dual_feasibility_tolerance',1e-9)
    for a,b,v in zip(lo,up,c): h.addVar(max(a,-1e30),min(b,1e30)); h.changeColCost(h.getNumCol()-1,v)
    for r,a,b in zip(rows,l,u): h.addRow(max(a,-1e30),min(b,1e30),len(r),[j for j,_ in r],[v for _,v in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
def exact(L,e):
    lo,up,c,rows,l,u=L; q=exbb.solve(([max(a,-1e10) for a in lo],[min(b,1e10) for b in up],c,[False]*len(lo),rows,l,u),lambda i:F(e),tl=60); return q[0],None if q[1] is None else float(q[1])
if __name__=='__main__':
    N,st,t=map(int,sys.argv[1:4]); C=dict.fromkeys(['ok','実行不能','悪い','良すぎ','偽の実行不能','結論なし','境目','未証明'],0); S={}
    for sd in range(st,st+N):
        L=gen(sd); a,z=ours(L,t); b,y=hi(L); tol=1e-6*(1+abs(y)) if b=='Optimal' else 0
        if a=='optimal' and b=='Optimal' and abs(z-y)<=tol: C['ok']+=1; continue
        if a=='infeasible' and b=='Infeasible': C['実行不能']+=1; continue
        try: (p,v),(p2,v2)=exact(L,0),exact(L,1e-6)
        except Exception as e: C['未証明']+=1; continue
        if a not in('optimal','infeasible'): k='結論なし'
        elif p!='証明' or p2!='証明': k='未証明'
        elif a=='infeasible': k='偽の実行不能' if v is not None else '境目' if v2 is not None else '実行不能'
        elif v is not None and z>v+1e-6*(1+abs(v)): k='悪い'
        elif v2 is None or z<v2-1e-6*(1+abs(v2)): k='良すぎ'
        elif v is not None and abs(z-v)<=1e-6*(1+abs(v)): k='ok'
        else: k='境目'
        C[k]+=1
        if k not in('ok','実行不能'): S.setdefault(k,[]).append(sd)
    print('結果',C,{k:v[:15] for k,v in S.items()})

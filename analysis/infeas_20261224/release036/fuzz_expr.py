"""式の足し引きの打ち消しの検査 (MIP・LP): fuzz_expr.py 始 終 T。係数は 0.1 刻み。係数を 1〜4 個の和に分け、打ち消しの組 (+a・−a) を混ぜ、
quicksum・+=・−=・両辺・括弧の定数倍 で式を作る。正解は、係数を k/10 のまま 1 度に渡したモデル (同じ版) と、整数の係数 (10 倍) のモデルの値。"""
import random,sys,warnings
from enomoto_solver import Model,quicksum
def build(sd,mode):
    r=random.Random(sd); n=r.randint(2,7); isint=[r.random()<(0.7 if sd%2 else 0.0) for _ in range(n)]
    m=Model(); v=[m.add_variable(int if b else float,0,r.choice([1,1,3,10])) for b in isint]
    cost=[r.randint(-6,4) for _ in range(n)]; rows=[]
    for _ in range(r.randint(2,6)):
        js=[j for j in range(n) if r.random()<.6] or [0]
        rows.append(({j:r.choice([0,0,1,-1,1,-1])*r.randint(1,30) for j in js},r.choice(['<=','<=','>=','==']) if r.random()<.5 else '<=',None))
    x0=[r.randint(0,1) for _ in range(n)]
    q=random.Random(sd+9)
    def scal(k):
        t=q.randrange(3)
        if t==0: return 0.1*k
        if t==1: return k/10
        s=0.0
        for _ in range(abs(k)): s+=0.1 if k>0 else -0.1
        return s
    m.set_objective(sum((c*x for c,x in zip(cost,v)),0*v[0]))
    for co,s,_ in rows:
        a=sum(k*x0[j] for j,k in co.items()); b=a+(r.randint(0,10) if s=='<=' else -r.randint(0,10) if s=='>=' else 0)
        if mode=='int': L=sum((k*v[j] for j,k in co.items()),0*v[0]); R=b
        elif mode=='one': L=sum((k/10*v[j] for j,k in co.items() if k),0*v[0]); R=b/10
        else:
            parts=[]
            for j,k in co.items():
                rem=k
                for _ in range(q.randint(0,3)):
                    p=q.randint(-40,40); parts.append((j,p)); rem-=p
                parts.append((j,rem))
            q.shuffle(parts); w=q.randrange(4); R=scal(b)
            T=[(scal(p),j) for j,p in parts]
            if w==0: L=quicksum(c*v[j] for c,j in T)+0*v[0]
            elif w==1:
                L=0*v[0]
                for c,j in T:
                    if q.random()<.5: L+=c*v[j]
                    else: L-=(-c)*v[j]
            elif w==2:
                h=len(T)//2; L=sum((c*v[j] for c,j in T[:h]),0*v[0]); R=R-sum((c*v[j] for c,j in T[h:]),0*v[0])
            else: L=3*sum((c*v[j] for c,j in T),0*v[0]); R=3*R
        m.add_constraint(L<=R if s=='<=' else L>=R if s=='>=' else L==R)
    return m
a,b,th=map(int,sys.argv[1:4]); e=[0,0]; ref=0; ex=[]
for sd in range(a,b):
    r=[build(sd,k).solve(log=False,threads=th) for k in('int','one','mix')]
    val=lambda q:q.objective if q.status=='optimal' else q.status
    same=lambda x,y:(x==y) if isinstance(x,str) or isinstance(y,str) else abs(x-y)<=1e-6*(1+abs(x))
    if not same(val(r[0]),val(r[1])): ref+=1
    if not same(val(r[0]),val(r[2])): e[sd%2]+=1; ex.append((sd,val(r[0]),val(r[2])))
print(f"{a}-{b} {th}T 誤り LP {e[0]} MIP {e[1]} (分けない形の誤り {ref}) 例 {ex[:4]}",flush=True)

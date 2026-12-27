"""式を作る速さ: exprspeed.py (PYTHONPATH で版を選ぶ)。5 回の最小の秒"""
import time
from enomoto_solver import Model, quicksum
N=100000; m=Model(); xs=[m.add_variable(int,0,1) for _ in range(N)]
def T(f):
    b=9e9
    for _ in range(5):
        t=time.perf_counter(); f(); b=min(b,time.perf_counter()-t)
    return b
def pe():
    e=0*xs[0]
    for x in xs: e+=0.1*x
def pd():
    e=0*xs[0]
    for i in range(N): e+=0.1*xs[i%100]
s=quicksum(0.5*x for x in xs)
for n,f in [("quicksum 10 万項 (別々の変数)",lambda:quicksum(0.1*x for x in xs)),("+= 10 万項 (別々)",pe),("quicksum 10 万項 (100 変数の重なり)",lambda:quicksum(0.1*xs[i%100] for i in range(N))),("+= 10 万項 (重なり)",pd),("長い式どうしの引き算 (全部重なる)",lambda:s-s),("定数倍",lambda:2.0*s),("制約を足す",lambda:m.add_constraint(s<=5))]:
    print(f"{n}\t{T(f):.4f}")

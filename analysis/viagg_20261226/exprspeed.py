import time, gc
from enomoto_solver import Model, quicksum
def T(f,k=5):
    b=9e9
    for _ in range(k):
        gc.collect(); t=time.perf_counter(); f(); b=min(b,time.perf_counter()-t)
    return b
m=Model(); X=[m.add_variable(int,0,1) for _ in range(1000000)]
def iadd(ts):
    e=0*X[0]
    for t in ts: e+=t
for n in (100000,1000000):
    tt=[0.1*x for x in X[:n]]; rr=[0.1*x for x in X[:1000]]*(n//1000)
    print("R",n,"quicksum 別の変数 %.3f 重なり %.3f  += 別 %.3f 重なり %.3f"%(T(lambda:quicksum(tt)),T(lambda:quicksum(rr)),T(lambda:iadd(tt)),T(lambda:iadd(rr))), "式どうしの和 (n 項) %.3f"%T(lambda: big+big2) if False else "", end=" ")
    big=quicksum(tt); big2=quicksum(rr)
    print("n項+n項 %.3f 定数倍 %.3f 重なり式の定数倍 %.4f"%(T(lambda:big+big),T(lambda:2*big),T(lambda:2*big2)))
print("R 小さい式 0.1*x+0.2*y-0.3*z を 10 万回 %.3f"%T(lambda:[0.1*X[0]+0.2*X[1]-0.3*X[2] for _ in range(100000)],3))
print("R 作る 項 1e6: %.3f"%T(lambda:[0.1*x for x in X],3))

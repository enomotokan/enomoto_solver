"""同じ機械への割り当て (最大の終わりの時刻を最小化): 刻みを見落とすと下界の端数で上限まで走る。pcmax.py 件数 秒"""
import random,sys,time
from enomoto_solver import Model,quicksum
for s in range(int(sys.argv[1])):
    r=random.Random(s); m=r.randint(3,5); n=r.randint(15,30); w=[r.randint(10,100) for _ in range(n)]
    M=Model(); x=[[M.add_variable(int,0,1) for _ in range(m)] for _ in range(n)]; z=M.add_variable(float,0,float("inf"))
    for i in range(n): M.add_constraint(quicksum(x[i])==1)
    for k in range(m): M.add_constraint(quicksum(w[i]*x[i][k] for i in range(n))-z<=0)
    M.set_objective(z,"minimize"); t=time.time(); q=M.solve(log=False,threads=1,time_limit=float(sys.argv[2])); print(s,q.status,round(q.objective,6),-(-sum(w)//m),round(time.time()-t,2),flush=True)

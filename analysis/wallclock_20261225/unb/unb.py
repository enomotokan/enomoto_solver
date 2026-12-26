# 有界でない緩和を持つ小さい整数計画: 実行可能性の道 (UNB_FEAS) を通す。番号ごとの答えと所要を出す
import random,sys,time
from enomoto_solver import quicksum
from enomoto_solver import Model
n0=150
for s in ([int(v) for v in sys.argv[2:]] or range(n0)):
    r=random.Random(s); M=Model(); k=r.randint(4,9)
    x=[M.add_variable(int,0,float("inf")) for _ in range(k)]
    # 差の等式 (偶奇で実行不能になりうる) を足し、上には開いたまま
    for _ in range(r.randint(1,5)):
        a=[r.choice([-15,-10,-6,-4,3,6,10,12,15]) for _ in range(k)]
        M.add_constraint(quicksum(c*v for c,v in zip(a,x))==r.randint(-40,40))
    M.set_objective(sum(r.randint(1,5)*v for v in x),sense="maximize")
    t=time.time()
    try: q=M.solve(threads=int(sys.argv[1]),log=False); st=str(q.status)
    except Exception as e: st=type(e).__name__+':'+str(e)[:60]
    print(s,st,flush=True); print(s,round(time.time()-t,2),file=sys.stderr)

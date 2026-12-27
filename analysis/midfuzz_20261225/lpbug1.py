"""tests/data/lp_bugs の 1 問を 1 回解いて状態と値を出す (札は環境変数で): python3 lpbug1.py 名前 スレッド数"""
import json, sys
from enomoto_solver import Model
L = open(f'/home/user/enomoto_solver/tests/data/lp_bugs/{sys.argv[1]}.txt').read().split('\n')
n, m = map(int, L[0].split()); M = Model(); xs = []; c = []
for k in range(n):
    t = L[1 + k].split(); xs.append(M.add_variable(int if len(t) > 3 and t[3] == 'i' else float, float(t[0]), float(t[1]))); c.append(float(t[2]))
M.set_objective(sum(a * x for a, x in zip(c, xs)))
for k in range(m):
    t = L[1 + n + k].split(); lo, up, q = float(t[0]), float(t[1]), int(t[2]); e = sum(float(t[4 + 2 * i]) * xs[int(t[3 + 2 * i])] for i in range(q))
    if lo == up: M.add_constraint(e == lo)
    else:
        if lo > -1e300: M.add_constraint(e >= lo)
        if up < 1e300: M.add_constraint(e <= up)
s = M.solve(threads=int(sys.argv[2]), mip_rel_gap=0.0, time_limit=30.0)
print(json.dumps({'status': s.status, 'obj': s.objective}))

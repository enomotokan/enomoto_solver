"""同じ列の 1 列だけの等式が同じ回に 2 本できる、実行不能な小さい問題 (前処理 rowsingleton の見落とし)。
使い方: python3 two_singletons.py 作業木"""
import sys; sys.path.insert(0, sys.argv[1] + "/python")
from enomoto_solver import Model
def run(name, t, rows, up, extra=0):
    M = Model(); x = [M.add_variable(t, 0, u) for u in up]; e = [M.add_variable(t, 0, 9) for _ in range(2 * extra)]
    M.set_objective(sum((3 + i) * v for i, v in enumerate(x + e)))
    for r, b in rows: M.add_constraint(sum(a * x[j] for j, a in r) == b)
    for i in range(extra): M.add_constraint(2 * e[2 * i] + 3 * e[2 * i + 1] >= 7 + i)
    s = M.solve(); print("RESULT", name, s, [v.value for v in x] if "ptimal" in str(s) else "", flush=True)
for t in (float, int):
    run(f"{t.__name__}: x + f = 1, x + g = 2 (f = g = 0 に固定)", t, [([(0, 1), (1, 1)], 1), ([(0, 1), (2, 1)], 2)], [5, 0, 0])
run("float: -x + 2y = 2, 2x - y = 4, -x = -3 (0.3.7 は「最適」と誤答する)", float, [([(0, -1), (1, 2)], 2), ([(0, 2), (1, -1)], 4), ([(0, -1)], -3)], [20, 8])
run("int: 3a - y = 5, 3b + y = 2", int, [([(0, 3), (2, -1)], 5), ([(1, 3), (2, 1)], 2)], [4, 14, 8])

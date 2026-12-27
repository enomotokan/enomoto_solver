"""小さい係数の行で誤る形が、普通の書き方から出るか: PYTHONPATH=置き場 [ENOMOTO_PRESOLVE_TINYROW=1] python3 tinyexpr.py
どれも x の係数は数学では 0。x・y・z は [0, 1]、min -x (+ y)、正しい値は -1。式 = モデルの式の中で打ち消す、数 = 式に入れる前に Python の数で計算する"""
import itertools
from enomoto_solver import Model
def solve(T, f):
    m = Model(); x, y = (m.add_variable(T, 0, 1) for _ in "xy"); m.set_objective(-1 * x); f(m, x, y); s = m.solve(); return s.objective
W = {
 "式 0.1x*3 - 0.3x + y <= 0": lambda m, x, y: m.add_constraint(0.1 * x * 3 - 0.3 * x + y <= 0),
 "式 3*(0.1x) + y == 0.3x": lambda m, x, y: m.add_constraint(3 * (0.1 * x) + y == 0.3 * x),
 "式 0.1x+0.2x+y <= 0.3x": lambda m, x, y: m.add_constraint(0.1 * x + 0.2 * x + y <= 0.3 * x),
 "式 0.1x+0.2x == 0.3x": lambda m, x, y: m.add_constraint(0.1 * x + 0.2 * x == 0.3 * x),
 "式 1.1*(1.1x) + y <= 1.21x": lambda m, x, y: m.add_constraint(1.1 * (1.1 * x) + y <= 1.21 * x),
 "数 (0.1*3-0.3)x + y <= 0": lambda m, x, y: m.add_constraint((0.1 * 3 - 0.3) * x + y <= 0),
 "数 (0.1*3-0.3)x + y == 0": lambda m, x, y: m.add_constraint((0.1 * 3 - 0.3) * x + y == 0),
 "数 (0.1*3-0.3)x <= 0": lambda m, x, y: m.add_constraint((0.1 * 3 - 0.3) * x <= 0),
 "数 (1.1*1.1-1.21)x + y <= 0": lambda m, x, y: m.add_constraint((1.1 * 1.1 - 1.21) * x + y <= 0),
}
if __name__ == "__main__":
    for k, f in W.items(): print("R", k, "| 整数", solve(int, f), "| 連続", solve(float, f))
    # 3 数の打ち消し a+b-c (c = 十進で a+b) を、式の中と数で全部: 0.1..2.0 の組
    for kind in ("式", "数"):
        n = res = bad = 0
        for i, k in itertools.combinations_with_replacement(range(1, 21), 2):
            a, b, c = i / 10, k / 10, (i + k) / 10; n += 1; res += a + b - c != 0
            f = (lambda m, x, y: m.add_constraint(a * x + b * x - c * x + y <= 0)) if kind == "式" else (lambda m, x, y: m.add_constraint((a + b - c) * x + y <= 0))
            bad += abs(solve(int, f) + 1) > 1e-6
        print("R 組", kind, n, "残りが出る", res, "誤答", bad)

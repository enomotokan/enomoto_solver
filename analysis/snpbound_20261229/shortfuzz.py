"""成分分解の、下界のない成分の LP 緩和の確かめ: PYTHONPATH=<版> ENOMOTO_MIP_LOG=1 python shortfuzz.py 件数 開始種 [秒 0.5] 2> ログ
ごく小さい成分 1〜4 個 (流れの保存の行 1〜3 本、整数と連続、無限の上限) と大きいナップサックの成分 1 個 (1000 列・40 行) を並べ、短い時間で打ち切る。
小さい成分は時間の持ち分が 1 ミリ秒に満たず、下界なしで止まる。返る下界が、HiGHS の見つけた解の値を越えたら誤り。下界が有限でない数も数える"""
import math, os, random, sys
import highspy
from enomoto_solver import Model
inf = math.inf; N, S0 = int(sys.argv[1]), int(sys.argv[2]); TL = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5


def gen(s):
    r = random.Random(s); C, U, I, R = [], [], [], []
    for _ in range(r.randint(1, 4)):  # 流れの保存の行 1〜3 本: 入る列の費用 > 出る列の得 なので有界
        w = r.choice([1.0, 100.0, 10000.0]); k = r.randint(1, 3); b = len(C)
        for _ in range(k): C += [w * r.uniform(1, 1.2), -w * r.uniform(0.8, 0.99995), w * r.uniform(-0.5, 0.5)]; U += [inf, inf, r.randint(1, 60)]; I += [r.random() < 0.3, r.random() < 0.3, r.random() < 0.6]
        for t in range(k):
            row = [(b + 3 * t, -1.0), (b + 3 * t + 1, 1.0), (b + 3 * t + 2, r.choice([-1.0, 1.0]))]
            if t: row += [(b + 3 * t - 2, 1.0)]  # 前の段から出た分だけ余計に入れる (有界のまま)
            R.append((row, r.uniform(-20, 20)))
    b = len(C)
    for _ in range(1000): C.append(-r.randint(10, 99)); U.append(1); I.append(True)
    for _ in range(40): R.append(([(b + j, r.randint(5, 99)) for j in range(1000)], 13000 + r.randint(0, 9000)))
    return C, U, I, R


bad = noinf = tl = 0
for s in range(S0, S0 + N):
    C, U, I, R = gen(s); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", 1.0); h.setOptionValue("threads", 1)
    m = Model(); X = []
    for c, u, i in zip(C, U, I): h.addCol(c, 0, min(u, highspy.kHighsInf), 0, [], []); X.append(m.add_variable(int if i else float, 0, u))
    h.changeColsIntegrality(sum(I), [j for j, i in enumerate(I) if i], [highspy.HighsVarType.kInteger] * sum(I))
    for t, u in R: h.addRow(-highspy.kHighsInf, u, len(t), [j for j, _ in t], [float(a) for _, a in t]); m.add_constraint(sum(a * X[j] for j, a in t) <= u)
    m.set_objective(sum(c * x for c, x in zip(C, X))); h.run(); z = h.getInfo().objective_function_value
    if h.getInfo().primal_solution_status != 2: print("HiGHS に解がない", s); continue
    q = m.solve(mip_rel_gap=0.0, log=False, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), time_limit=TL); b = q.best_bound
    if q.status != "optimal": tl += 1; noinf += b is None or not math.isfinite(b)
    if b is not None and b > z + 1e-6 * max(1, abs(z)): bad += 1; print("誤り", s, q.status, "下界", b, "HiGHS の解", z, flush=True)
print(f"問題 {N} 打ち切り {tl} 下界が有限でない {noinf} 誤り {bad}")

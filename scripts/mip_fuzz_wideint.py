"""係数 1 と 1e5〜1e9 の混ざった小さな整数計画の fuzz: python3 mip_fuzz_wideint.py 件数 [開始シード]
2〜5 列・2〜5 行、係数は ±1・±2・±M・±(M ± 1)・±M/2 など、右辺は無作為な整数点での値 (とその ±1)。総当たりを整数の計算で行うので正解は厳密。
bad = 正解より悪い値を最適と返すか、解があるのに実行不能と返す (最適解を切った)。loose = 正解より良い値 (行の許容誤差の内の破れ。大きい係数の行では
絶対 1 の破れが相対 1e-9 になる) で、数えるだけ。発見法が先に解を見つけると隠れるので ENOMOTO_MIP_PRECHAIN=0 も試す"""
import itertools, os, random, sys, time
from enomoto_solver import Model
def gen(seed):
    g = random.Random(f"wide{seed}"); n, m = g.randint(2, 5), g.randint(2, 5); M = g.choice([10 ** 5, 10 ** 6, 10 ** 7, 10 ** 8, 10 ** 9, g.randint(10 ** 5, 10 ** 9)]); V = []
    for _ in range(n): lo = g.choice([0, 0, 0, 1, 5, -3]); V.append((lo, lo + g.choice([1, 1, 2, 5, 9])))
    x0 = [g.randint(*v) for v in V]; R = []
    for _ in range(m):
        S = g.sample(range(n), g.choice([2, 2, 3, n]) if n > 2 else 2); wide = g.random() < 0.6
        r = {j: g.choice([1, -1]) * (g.choice([1, 1, 2, M, M, M + 1, M - 1, M // 2, 2 * M]) if wide else g.choice([1, 1, 1, 2, 9])) for j in S}; a = sum(v * x0[j] for j, v in r.items()); k = g.random()
        d = g.choice([0, 0, 0, 1, 1, M if wide else 2]); R.append((r, a, a) if k < 0.3 else (r, None, a + d) if k < 0.65 else (r, a - d, None))
    return V, R, [g.choice([-3, -1, -1, 0, 0, 1, 1, 2]) for _ in V]
def best(q):
    V, R, c = q; b = None
    for x in itertools.product(*[range(l, u + 1) for l, u in V]):
        z = sum(a * y for a, y in zip(c, x))
        if (b is None or z < b) and all((a is None or s >= a) and (u is None or s <= u) for r, a, u in R for s in [sum(v * x[j] for j, v in r.items())]): b = z
    return b
def ours(q):
    V, R, c = q; m = Model(); x = [m.add_variable(int, float(l), float(u)) for l, u in V]
    for r, a, b in R:
        e = sum(float(v) * x[j] for j, v in r.items()); m.add_constraint(e == float(a) if a is not None and a == b else e <= float(b) if a is None else e >= float(a))
    m.set_objective(sum(float(a) * y for a, y in zip(c, x)) + 0.0 * x[0]); s = m.solve(mip_rel_gap=0.0, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1"))); return s.status, s.objective
if __name__ == "__main__":
    N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = loose = 0; t0 = time.time()
    for sd in range(st, st + N):
        q = gen(sd); o = best(q); s, z = ours(q)
        if s != "optimal" or z > o + 1e-4: bad += 1; print("bad seed", sd, s, z, "正解", o, flush=True)
        elif z < o - 1e-4: loose += 1; loose < 6 and print("loose seed", sd, z, "正解", o, flush=True)
    print(f"bad {bad} loose {loose} of {N} time {time.time() - t0:.1f}"); sys.exit(bad > 0)

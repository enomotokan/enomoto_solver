"""式の足し算を、値も誤差の見積もりも 1 ビットも変えずに速くする案。使い方: python3 addfast.py (同じ結果かの確かめと、交互の計測)"""
import random, struct, time, gc
from statistics import median
import enomoto_solver.function as F
from enomoto_solver import Model, quicksum
U, OUT = F._U, F._OUTER
old_add = F._add_terms

def new_add(coeffs, err, other, sign):
    oerr = other._err
    for j, c in other.coeffs.items():
        if sign < 0.0:
            c = -c
        old = coeffs.get(j)
        if old is None:
            coeffs[j] = c
            if oerr is not None and j in oerr:
                if err is None:
                    err = {}
                err[j] = err.get(j, 0.0) + oerr[j]
            continue
        v = old + c
        if err is None:
            err = {}
        if (old > 0.0 and c > 0.0) or (old < 0.0 and c < 0.0):
            # 同じ符号: |old| + |c| は丸めまで |v| に等しく、|v| は大きいほう以上なので _OUTER の線には掛からない
            a = v if v > 0.0 else -v
            e = err.get(j, 0.0) + U * a
            if oerr is not None:
                e += oerr.get(j, 0.0)
            err[j] = e
            coeffs[j] = v if a > 2.0 * e else (0.0 if a <= 2.0 * e else v)
        else:
            e = err.get(j, 0.0) + U * (abs(old) + abs(c))
            if oerr is not None:
                e += oerr.get(j, 0.0)
            err[j] = e
            coeffs[j] = 0.0 if abs(v) <= max(2.0 * e, OUT * max(abs(old), abs(c))) else v
    return err

bits = lambda d: None if d is None else [(j, struct.pack("d", x + 0.0)) for j, x in d.items()]
def check(n=300000):
    rng = random.Random(1); m = Model(); X = [m.add_variable(int, 0, 1) for _ in range(4)]; bad = drop = 0
    pool = [0.1, 0.2, 0.3, -0.3, 1/3, 1e6, -1e6, 1e-7, 1e-11, 0.0, -0.0, 5e-324, 1e308, -1e308, float("inf"), float("nan"), 1.0, -1.0]
    def expr(d):
        if d == 0:
            return (rng.choice(pool) if rng.random() < .8 else rng.uniform(-2, 2)) * X[rng.randrange(4)]
        a, b = expr(d - 1), expr(rng.randrange(d)); r = rng.random()
        return a + b if r < .5 else a - b if r < .8 else rng.choice([2.0, -0.1, 3.0]) * (a + b)
    for _ in range(n):
        st = rng.getstate(); d = rng.randrange(1, 6)
        F._add_terms = old_add; a = expr(d); rng.setstate(st); rng.randrange(1, 6)
        F._add_terms = new_add; b = expr(d)
        bad += bits(a.coeffs) != bits(b.coeffs) or bits(a._err) != bits(b._err); drop += 0.0 in a.coeffs.values()
    print("乱数の式", n, "食い違い", bad, "係数 0 を含む式", drop)

def bench(k=7):
    m = Model(); N = 1000000; X = [m.add_variable(int, 0, 1) for _ in range(N)]
    tt = [0.1 * x for x in X]; rr = [0.1 * x for x in X[:1000]] * (N // 1000)
    ss = [(0.1 if i % 2000 < 1000 else -0.1) * X[i % 1000] for i in range(N)]
    F._add_terms = old_add; big = quicksum(tt)
    def iadd(ts):
        e = 0 * X[0]
        for t in ts: e += t
    C = {"quicksum 別の変数": lambda: quicksum(tt), "quicksum 重なり (同じ符号)": lambda: quicksum(rr), "quicksum 重なり (符号が交互)": lambda: quicksum(ss),
         "+= 別の変数": lambda: iadd(tt), "+= 重なり": lambda: iadd(rr), "100 万項どうしの和": lambda: big + big,
         "3 項の式 10 万回": lambda: [0.1*X[0]+0.2*X[1]-0.3*X[2] for _ in range(100000)]}
    for nm, f in C.items():
        R = {0: [], 1: []}
        for i in range(k):
            for w in ((0, 1) if i % 2 == 0 else (1, 0)):
                F._add_terms = new_add if w else old_add
                gc.collect(); t = time.perf_counter(); f(); R[w].append(time.perf_counter() - t)
        a, b = median(R[0]), median(R[1]); print("%s: %.3f -> %.3f (%.2f 倍)" % (nm, a, b, b / a))
check(); bench()

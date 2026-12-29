"""末尾の桁だけ違う係数を持つ小さな 0-1 問題の検査: python3 scripts/mip_fuzz_tailbits.py 件数
(または 始 終 [スレッド数]。スレッド数の既定は ENOMOTO_MIP_THREADS、なければ 1)
係数は 0.1 刻み。同じ値を 0.1*k・k/10・小さい項の和の 3 通りで作り、末尾の 1〜数 ulp だけ違わせる。
正解は、係数を 10 倍した整数の行での総当たり (守る点と破る点は 0.1 以上離れている)。"""
import itertools, os, random, sys
from enomoto_solver import Model
def num(r, k):
    t = r.randrange(3)
    if t == 0: return 0.1 * k
    if t == 1: return k / 10
    s = 0.0
    for _ in range(abs(k)): s += 0.1 if k > 0 else -0.1
    return s
def make(seed):
    r = random.Random(seed); n = r.randint(2, 9)
    cost = [r.randint(-6, 3) for _ in range(n)]; rows = []
    ys = r.sample(range(n), r.randint(1, max(1, n // 3)))
    for j in range(n):          # x_j <= y の行 (1 本ずつか、まとめた形)
        if j not in ys and r.random() < 0.7:
            k = r.randint(1, 9); y = r.choice(ys); rows.append(([(j, k), (y, -k)], '<=', 0))
    for y in ys:
        if r.random() < 0.4:
            xs = [j for j in range(n) if j not in ys and r.random() < 0.5]
            if xs:
                ks = [r.randint(1, 9) for _ in xs]; rows.append((list(zip(xs, ks)) + [(y, -sum(ks))], '<=', 0))
    for _ in range(r.randint(0, 3)):   # 他の行 (右辺も 0.1 刻み)
        xs = [j for j in range(n) if r.random() < 0.6]
        if xs:
            ks = [r.choice([-1, 1, 1]) * r.randint(1, 9) for _ in xs]
            rows.append((list(zip(xs, ks)), r.choice(['<=', '>=', '>=', '=='] if r.random() < 0.2 else ['<=', '>=', '>=']), sum(k for k in ks if r.random() < 0.5)))
    out = []
    for t, s, b in rows:
        if s != '==' and r.random() < 0.5: t = [(j, -k) for j, k in t]; b = -b; s = {'<=': '>=', '>=': '<='}[s]
        out.append((t, s, b))
    fl = [([(j, num(r, k)) for j, k in t], s, num(r, b)) for t, s, b in out]
    return n, cost, out, fl
def truth(n, c, rows):
    best = None
    for x in itertools.product((0, 1), repeat=n):
        if all((v <= b if s == '<=' else v >= b if s == '>=' else v == b) for t, s, b in rows for v in [sum(k * x[j] for j, k in t)]):
            o = sum(a * b for a, b in zip(c, x)); best = o if best is None else min(best, o)
    return best
def solve(n, c, fl, th):
    m = Model(); v = [m.add_variable(int, 0, 1) for _ in range(n)]
    m.set_objective(sum((a * x for a, x in zip(c, v)), 0 * v[0]))
    for t, s, b in fl:
        e = sum((a * v[j] for j, a in t), 0 * v[0]); m.add_constraint(e <= b if s == '<=' else e >= b if s == '>=' else e == b)
    return m.solve(log=False, threads=th)
if __name__ == "__main__":
    v = [int(w) for w in sys.argv[1:4]] or [1000]; a, b = v[:2] if len(v) > 1 else (0, v[0])
    th = v[2] if len(v) > 2 else int(os.environ.get("ENOMOTO_MIP_THREADS", "1")); bad = []
    for sd in range(a, b):
        n, c, ex, fl = make(sd); t = truth(n, c, ex); m = solve(n, c, fl, th)
        st = m.status; o = m.objective if st == 'optimal' else None
        ok = (t is None and 'infeas' in st) or (t is not None and o is not None and abs(o - t) < 1e-6)
        if not ok: bad.append(sd); print(sd, '正', t, '答', st, o, flush=True) if len(bad) <= 15 else None
    print(f"{a}-{b} {th}T bad {len(bad)} of {b - a}"); sys.exit(bool(bad))

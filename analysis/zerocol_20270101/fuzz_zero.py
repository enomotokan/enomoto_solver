"""ENOMOTO_MIP_ZEROCOL の誤答の確かめ: python3 fuzz_zero.py <問題数> <開始の種> [スレッド 1]
整数の点 x0 から作った等式 (係数 -3..3) と不等式の小さい MIP (0-1・一般整数・下限が 0 でない列・連続列)。等式が多いので、LP の領域でいつも境界にある列がよく出る。
答えは整数列の総当たり (連続列は 1 本まで、残りの区間を直に計算)。最適値のすぐ上を打ち切り値として渡し、解は渡さない: 固定が最適解を切れば「解なし」か悪い値になって表に出る。
実行不能の問題 (右辺を乱した分) は実行不能と答えるかも見る。1 問ごとに fork した子で解く。"""
import itertools, json, os, random, re, sys, tempfile, time
from pathlib import Path
import numpy as np
sp = Path(__file__).resolve().parents[2] / "scripts/mip_fuzz_vs_highs.py"
ns = {}; exec(compile(open(sp).read().split("N=int(sys.argv[1])")[0], str(sp), "exec"), ns); ours = ns["ours"]
inf = float("inf")

INF = set(); REP = [0, 0]
def gen(seed):
    INF.clear()
    g = random.Random(seed); n = g.randint(8, 14); con = g.random() < 0.3
    lo = [g.choice([0, 0, 0, 0, -2, 1]) if g.random() < 0.3 else 0 for _ in range(n)]
    up = [l + (g.randint(2, 3) if g.random() < 0.12 else 1) for l in lo]
    x0 = [l if g.random() < 0.6 else g.randint(l, u) for l, u in zip(lo, up)]
    c = [float(g.randint(-9, 9)) for _ in range(n)]; it = [True] * n
    if con: lo.append(0); up.append(g.randint(2, 6)); x0.append(up[-1] * 0.5); c.append(float(g.randint(-5, 5))); it.append(False)
    N = len(lo); rows, rl, ru = [], [], []
    plant = g.random() < 0.8
    if plant:
        # 植え込み: d >= 0 (一部は上限側で d <= 0) の台 Z で x0 を境界に置き、k 本の等式の和が d x = d x0 になるようにする (1 行ずつでは分からない)
        Z = g.sample(range(n), g.randint(1, max(1, n // 3))); d = {}
        for j in Z:
            hi = g.random() < 0.3; x0[j] = up[j] if hi else lo[j]; d[j] = -g.randint(1, 2) if hi else g.randint(1, 2)
        k = g.randint(2, 3); last = dict(d)
        for _ in range(k):
            r = {j: g.choice([-2, -1, -1, 1, 1, 2]) for j in g.sample(range(N), min(N, g.randint(5, 9)))}
            rows.append([(j, float(a)) for j, a in r.items()]); b = sum(a * x0[j] for j, a in r.items()); rl.append(b); ru.append(b)
            for j, a in r.items(): last[j] = last.get(j, 0) - a
        r = [(j, float(a)) for j, a in last.items() if a]
        if r: rows.append(r); b = sum(a * x0[j] for j, a in r); rl.append(b); ru.append(b)
    for _ in range(g.randint(0, 2) if plant else g.randint(3, max(4, n // 2 + 1))):
        cs = g.sample(range(N), g.randint(3, min(7, N))); r = [(j, float(g.choice([-3, -2, -1, -1, 1, 1, 2, 3]))) for j in cs]
        b = sum(a * x0[j] for j, a in r)
        if con and any(j == N - 1 for j in cs) or plant or g.random() < 0.35: rows.append(r); rl.append(-inf); ru.append(float(np.floor(b)) + g.choice([0, 0, 1]))
        else:
            if g.random() < 0.04: b += 1
            rows.append(r); rl.append(b); ru.append(b)
    # FUZZ_INF=1: 下限 0 の列の組に x_j + x_k <= B を足し、総当たりの範囲だけ B までにする (解く側には上限を無限で渡す)
    if os.environ.get("FUZZ_INF"):
        z = [j for j in range(n) if lo[j] == 0]; g.shuffle(z)
        for j, k in zip(z[:4:2], z[1:4:2]):
            B = max(x0[j] + x0[k], g.randint(1, 2)); up[j] = up[k] = B; INF.update((j, k)); rows.append([(j, 1.0), (k, 1.0)]); rl.append(-inf); ru.append(float(B))
    return [float(v) for v in lo], [float(v) for v in up], c, it, rows, rl, ru

def brute(lp):
    lo, up, c, it, rows, rl, ru = lp; n = sum(it); con = len(it) > n
    X = np.array(list(itertools.product(*[range(int(l), int(u) + 1) for l, u in zip(lo[:n], up[:n])])), float)
    ylo = np.full(len(X), lo[n] if con else 0.0); yup = np.full(len(X), up[n] if con else 0.0); ok = np.ones(len(X), bool)
    for r, l, u in zip(rows, rl, ru):
        s = np.zeros(len(X)); ac = 0.0
        for j, a in r:
            if j < n: s += a * X[:, j]
            else: ac = a
        if ac == 0: ok &= (s >= l - 1e-9) & (s <= u + 1e-9)
        else:
            # 連続列のある行は両側とも見る (等式の片側だけを見ていた誤りを直した)
            p, q = ((l - s) / ac, (u - s) / ac) if ac > 0 else ((u - s) / ac, (l - s) / ac)
            ylo = np.maximum(ylo, p); yup = np.minimum(yup, q)
    ok &= ylo <= yup + 1e-9
    if not ok.any(): return None
    z = X @ np.array(c[:n])
    if con: z = z + np.where(c[n] >= 0, c[n] * ylo, c[n] * yup)
    return float(z[ok].min())

def child(lp, cut):
    rd, wr = os.pipe()
    with tempfile.TemporaryFile() as lf:
        pid = os.fork()
        if pid == 0:
            try:
                os.close(rd); os.dup2(lf.fileno(), 2); os.dup2(lf.fileno(), 1)
                if cut is not None: os.environ["ENOMOTO_MIP_CUTOFF"] = repr(cut); os.environ["ENOMOTO_MIP_CUTOFF_USER_TREE"] = "1"
                s, o, _ = ours(lp); os.write(wr, json.dumps([s, o]).encode())
            finally: os._exit(0)
        os.close(wr); buf = b""
        while b := os.read(rd, 65536): buf += b
        os.close(rd); os.waitpid(pid, 0); lf.seek(0); log = lf.read().decode(errors="replace")
    return (*json.loads(buf), log) if buf else ("crash", None, log)

N, st = int(sys.argv[1]), int(sys.argv[2]); bad = ninf = ran = hit = nfix = 0; t0 = time.time()
os.environ.setdefault("ENOMOTO_MIP_LOG", "1"); os.environ["ENOMOTO_MIP_THREADS"] = sys.argv[3] if len(sys.argv) > 3 else "1"; os.environ.setdefault("ENOMOTO_MIP_REL_GAP", "1e-9")
for sd in range(st, st + N):
    lp = gen(sd); z = brute(lp); lp = (lp[0], [inf if j in INF else u for j, u in enumerate(lp[1])], *lp[2:]); ninf += z is None
    s, o, log = child(lp, None if z is None else z + 1e-3 * (1 + abs(z)))
    m = re.findall(r"ZEROCOL: rows.*fixed (\d+), tightened (\d+)", log); ran += bool(m); k = sum(int(a) + int(b) for a, b in m); hit += k > 0; nfix += k; REP[0] += "(dual repaired)" in log; REP[1] += "(dual repaired)" in log and k > 0
    good = ("infeasible" in str(s).lower()) if z is None else (s == "optimal" and abs(o - z) <= 1e-6 * (1 + abs(z)))
    if not good:
        bad += 1
        if bad <= 10: print("seed", sd, "brute", z, "ours", s, o, "zerocol", m, flush=True)
print(f"bad {bad} of {N} | 実行不能 {ninf} | ZEROCOL が回った {ran}・固定か締めのあった {hit}・本数 {nfix}・双対の修復 {REP[0]} (うち固定か締めあり {REP[1]}) | {time.time() - t0:.0f} 秒")

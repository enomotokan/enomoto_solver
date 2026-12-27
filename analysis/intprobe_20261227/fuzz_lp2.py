"""連続列だけの等式の多い小さな LP (行の順はでたらめ、食い違いを混ぜる) を HiGHS と突き合わせる。同じ列の 1 列だけの行が 2 本できる段に届くかを、
診断つきの版 (wt_dbg、行 TWOSINGLE) で数え、届いた種を直す前の版・0.3.7 で解く。
使い方: python3 fuzz_lp2.py 作業木 問題数 開始seed {0,1,2,3 = 入口の形} [種の一覧の json]。形: 0 LP、1 LP で等式の伝播を切る、2 LP・自由列、3 MIP (無関係な整数列つき)"""
import json, os, random, sys, tempfile
wt, N, st, mode = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]); seeds = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else range(st, st + N)
sys.path.insert(0, wt + "/python"); here = os.path.dirname(os.path.abspath(__file__)); sp = here + "/../../scripts/mip_fuzz_vs_highs.py"
ns = {"__name__": "x"}; exec(compile(open(sp).read().split("N=int(sys.argv[1])")[0], sp, "exec"), ns); inf = float("inf")
from enomoto_solver import Model
if mode == 1: os.environ["ENOMOTO_T_EQPROP_ROUNDS"] = "0"
os.environ["ENOMOTO_MIP_THREADS"] = "1"
def gen(seed):
    g = random.Random(seed); n = g.randint(4, 12); x0 = [g.randint(0, 6) for _ in range(n)]
    lo = [0.0] * n; up = [float(g.choice([8, 12, 20])) for _ in range(n)]; it = [False] * n; c = [float(g.randint(-9, 20)) for _ in range(n)]
    if mode == 2:
        for j in range(n):
            if g.random() < 0.5: lo[j] = -inf; up[j] = inf; 
            elif g.random() < 0.5: up[j] = inf
    rows, rl, ru = [], [], []
    for i in range(n - g.randint(0, 2) + 1):  # 三角の形 (新しい列 1 本 + 前の列 0〜2 本)
        j = min(i, n - 1); r = {j: g.choice([1, -1, 2, 3])}
        for k in g.sample(range(j), min(j, g.randint(0, 2))): r[k] = g.choice([1, -1, 2, -3])
        v = float(sum(a * x0[k] for k, a in r.items())); k = g.random()
        if g.random() < 0.15: v += g.choice([1, -1, 1e-3, 1e-5, 1e-8])
        rows.append([(a, float(b)) for a, b in r.items()]); rl.append(v if k < 0.9 else -inf); ru.append(v if k < 0.8 or k >= 0.9 else inf)
    for _ in range(g.randint(1, 3)):  # 既にある列だけの余分な等式 (ここで食い違いが出る)
        r = {k: g.choice([1, -1, 2]) for k in g.sample(range(n), 2)}; v = float(sum(a * x0[k] for k, a in r.items())) + g.choice([0, 0, 1, -1, 1e-3, 1e-5])
        rows.append([(a, float(b)) for a, b in r.items()]); rl.append(v); ru.append(v)
    o = list(range(len(rows))); g.shuffle(o); rows, rl, ru = [[v[i] for i in o] for v in (rows, rl, ru)]
    if mode == 3: lo += [0.0, 0.0]; up += [5.0, 5.0]; it += [True, True]; c += [3.0, 4.0]; rows.append([(n, 2.0), (n + 1, 3.0)]); rl.append(4.0); ru.append(inf)
    return lo, up, c, it, rows, rl, ru
def viol(lp, x):
    """返した点の行・境界の破れの最大 (元の問題)"""
    lo, up, _, _, rows, rl, ru = lp; v = max([0.0] + [max(l - t, t - u) for l, t, u in zip(lo, x, up)])
    for r, l, u in zip(rows, rl, ru): t = sum(a * x[j] for j, a in r); v = max(v, l - t, t - u)
    return v
def ours(lp):
    rd, wr = os.pipe()
    with tempfile.TemporaryFile() as f:
        pid = os.fork()
        if pid == 0:
            try:
                os.dup2(f.fileno(), 1); os.dup2(f.fileno(), 2); r = ns["ours"](lp); os.write(wr, json.dumps([r[0], r[1], viol(lp, r[2]) if r[0] == "optimal" else 0]).encode())
            finally: os._exit(0)
        os.close(wr); b = os.read(rd, 999); os.close(rd); os.waitpid(pid, 0); f.seek(0); L = f.read().decode(errors="replace")
    return (*(json.loads(b) if b else ["crash", None, 0]), [l.split()[2:] for l in L.splitlines() if l.startswith("TWOSINGLE")])
bad = n = 0; hit = []; big = 0; sts = {}; vs = []; big2 = 0
for s in seeds:
    lp = gen(s); hs, ho = ns["highs"](lp); a, o, vi, t = ours(lp); vs.append(vi); big2 += vi > 1e-5; n += 1; sts[hs, a] = sts.get((hs, a), 0) + 1
    if t: hit.append(s); big += any(float(x[-1]) > 1e-6 for x in t)
    if hs == "Optimal": ok = a == "optimal" and abs(o - ho) <= 1e-4 * (1 + abs(ho))
    elif hs == "Infeasible": ok = a.startswith("infeasible")
    else: ok = a != "optimal"
    if not ok: bad += 1; print("BAD", s, hs, ho, a, o, "破れ %.1e" % vi, t[:2], flush=True) if bad <= 8 else None
print(f"形 {mode}: 違い {bad} / {n}、段に届いた {len(hit)} (うち食い違い > 1e-6: {big})", sts, "最大の破れ %.1e、> 1e-5 が %d 問" % (max(vs, default=0), big2))
if len(sys.argv) <= 5: json.dump(hit, open(os.path.join(here, f"hit{mode}.json"), "w"))

"""INTPROBE=a の誤答の確かめ: 端の試し固定が矛盾しやすい、一般の整数列の多い小さな問題を HiGHS と突き合わせる。
使い方: ENOMOTO_MIP_INTPROBE=a python fuzz_ip.py 作業木 問題数 [開始 seed] [スレッド数]
半分は HiGHS の最適値のすぐ上を打ち切り値に渡す (解は渡さない)。締めが最適解を切れば「解なし」か悪い値になって表に出る。
型 (seed % 4):
 0 台数: 仕事を機械の型に割り当て、型ごとの台数 (一般の整数、費用つき) × 容量で受ける
 1 台数の裏返し: x' = 上限 − x (上端を下げる側。下限は 0 とは限らない)
 2 多期の生産: 整数の生産量・在庫 (等式) と、期をまたぐ容量
 3 でたらめな等式・不等式の一般の整数計画 (実行不能も含む)"""
import json, os, random, re, sys, tempfile, time
wt, N = sys.argv[1], int(sys.argv[2]); start = int(sys.argv[3]) if len(sys.argv) > 3 else 0; th = int(sys.argv[4]) if len(sys.argv) > 4 else 1
sys.path.insert(0, wt + "/python"); os.environ["ENOMOTO_MIP_LOG"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../scripts")
sp = os.path.dirname(os.path.abspath(__file__)) + "/../../scripts/mip_fuzz_vs_highs.py"
ns = {}; exec(compile(open(sp).read().split("N=int(sys.argv[1])")[0], sp, "exec"), ns)
highs, ours = ns["highs"], ns["ours"]
inf = float("inf")


def gen(seed):
    g = random.Random(seed); kind = seed % 4
    lo, up, c, rows, rl, ru = [], [], [], [], [], []
    def col(l, u, cc): lo.append(float(l)); up.append(float(u)); c.append(float(cc)); return len(lo) - 1
    def row(r, l, u): rows.append(r); rl.append(float(l)); ru.append(float(u))
    if kind < 2:
        T, J = g.randint(2, 4), g.randint(8, 16); w = [g.randint(3, 20) for _ in range(J)]
        fam = [g.randrange(T) for _ in range(J)]
        U = [g.randint(2, 9) for _ in range(T)]; S = [g.randint(-3, 3) if kind else 0 for _ in range(T)]
        C = [g.randint(8, 25) for _ in range(T)]
        x = [col(S[t], S[t] + U[t], g.randint(20, 100) * (-1 if kind else 1)) for t in range(T)]
        load = [[] for _ in range(T)]
        for j in range(J):
            ts = {fam[j]} | ({g.randrange(T)} if g.random() < 0.7 else set()) | ({g.randrange(T)} if g.random() < 0.3 else set())
            y = [(col(0, 1, g.randint(0, 9)), t) for t in sorted(ts)]
            row([(a, 1.0) for a, _ in y], 1, 1)
            for a, t in y: load[t].append((a, float(w[j])))
        for t in range(T):
            if kind: row(load[t] + [(x[t], float(C[t]))], -inf, C[t] * (S[t] + U[t]))
            else: row(load[t] + [(x[t], -float(C[t]))], -inf, 0)
    elif kind == 2:
        P, H = g.randint(2, 3), g.randint(3, 5)
        X = [[col(0, g.randint(4, 15), g.randint(1, 30)) for _ in range(H)] for _ in range(P)]
        I = [[col(0, g.randint(0, 8), g.randint(0, 5)) for _ in range(H)] for _ in range(P)]
        a = [g.randint(1, 6) for _ in range(P)]
        for p in range(P):
            for h in range(H):
                d = g.randint(0, 9); q = g.randint(1, 3)
                row([(X[p][h], float(q)), (I[p][h], -1.0)] + ([(I[p][h - 1], 1.0)] if h else []), d, d if g.random() < 0.5 else inf)
        for h in range(H): row([(X[p][h], float(a[p])) for p in range(P)], -inf, g.randint(30, 80))
    else:
        n, m = g.randint(6, 14), g.randint(3, 8)
        for j in range(n):
            s = g.randint(-6, 4); col(s, s + g.choice([1, 2, 5, 11, 30]), g.choice([0, 1, -1]) * g.randint(0, 40))
        z = [g.randint(int(lo[j]), int(up[j])) for j in range(n)]
        for i in range(m):
            r = [(j, float(g.choice([-1, 1]) * g.randint(1, 13))) for j in sorted(g.sample(range(n), g.randint(2, 5)))]
            v = sum(a * z[j] for j, a in r) + (g.randint(-3, 3) if g.random() < 0.05 else 0); k = g.randrange(3)
            row(r, v if k == 0 else (v - g.randint(0, 6) if k == 1 else -inf), v if k == 0 else (v + g.randint(0, 6) if k == 2 else inf))
    return lo, up, c, [True] * len(lo), rows, rl, ru


def child(lp, cut):
    """fork した子で解く (環境変数は最初の読みで覚えられるため)。(状態, 目的値, ログ)"""
    rd, wr = os.pipe()
    with tempfile.TemporaryFile() as lf:
        pid = os.fork()
        if pid == 0:
            try:
                os.close(rd); os.dup2(lf.fileno(), 2); os.dup2(lf.fileno(), 1)
                if cut is not None: os.environ["ENOMOTO_MIP_CUTOFF"] = repr(cut); os.environ["ENOMOTO_MIP_CUTOFF_USER_TREE"] = "1"
                r = ours(lp); os.write(wr, json.dumps([r[0], r[1]]).encode())
            finally: os._exit(0)
        os.close(wr); buf = b""
        while (b := os.read(rd, 65536)): buf += b
        os.close(rd); os.waitpid(pid, 0); lf.seek(0); log = lf.read().decode(errors="replace")
    return (*json.loads(buf), log) if buf else ("crash", None, log)


os.environ["ENOMOTO_MIP_THREADS"] = str(th); os.environ.setdefault("ENOMOTO_MIP_REL_GAP", "1e-9"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
bad, cnt, inf_n, called, tight = [0] * 4, [0] * 4, [0] * 4, [0] * 4, [0] * 4; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed); k = seed % 4
    if os.environ.get("FUZZ_SEED_LOG"): open(os.environ["FUZZ_SEED_LOG"], "a").write(f"{seed} highs\n")
    hs, ho = highs(lp)
    if os.environ.get("FUZZ_SEED_LOG"): open(os.environ["FUZZ_SEED_LOG"], "a").write(f"{seed} {hs} ours\n")
    if hs not in ("Optimal", "Infeasible"): continue
    cnt[k] += 1; inf_n[k] += hs == "Infeasible"
    cut = ho + 1e-3 * (1 + abs(ho)) if hs == "Optimal" and (seed // 4) % 2 else None
    s, o, log = child(lp, cut)
    h = [int(a) + int(b) for a, b in re.findall(r"INTPROBE a: .*tightened (\d+) with cost \+ (\d+) without", log)]
    called[k] += bool(h); tight[k] += any(h)
    if (s != "infeasible") if hs == "Infeasible" else (s != "optimal" or abs(o - ho) > 1e-6 * (1 + abs(ho))):
        bad[k] += 1; print("BAD seed", seed, "highs", hs, ho, "ours", s, o, "cutoff", cut, flush=True)
print(f"bad {sum(bad)} of {sum(cnt)} | 型ごと: bad {bad} 解いた {cnt} 実行不能 {inf_n} 探りが動いた {called} 締まった {tight} | {time.time() - t0:.0f}s")

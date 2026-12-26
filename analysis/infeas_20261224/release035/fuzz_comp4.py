"""成分に分かれる MIP を 4 スレッドで解き、異常終了・誤答を探す: fuzz_comp4.py 問題数 [開始の種] [回数]
2〜5 個の独立な小問題 (多次元ナップサック・集合被覆・一般化割当・容量つき施設配置・整数ナップサック) を並べ、行と列を無作為に混ぜる。根のカットと LP プロービングが
回る大きさにしてある。真の値は、小問題を HiGHS (gap 0) で 1 つずつ解いた和。1 問ずつ別プロセスで解くので、落ちても続く。同じ問題を「回数」回解く (並列の競合を拾う)。
環境変数はそのまま子に渡す。ENOMOTO_FC_T=スレッド数 (既定 4)"""
import json, os, random, subprocess, sys
INF = float("inf")

def comp(g):
    """(列 [(下限, 上限, 整数か, 目的)], 行 [(項, 下, 上)])、最小化"""
    k = g.choice(["mkp", "cover", "gap", "fl", "ikp"]); C, R = [], []
    if k in ("mkp", "ikp"):
        n, m = g.randint(12, 30), g.randint(2, 6); u = 1 if k == "mkp" else 4
        W = [[g.randint(5, 99) for _ in range(n)] for _ in range(m)]
        C = [(0, u, True, -(sum(W[i][j] for i in range(m)) / m + g.randint(-10, 15))) for j in range(n)]
        R = [([(j, float(W[i][j])) for j in range(n)], -INF, float(u * sum(W[i]) // 3)) for i in range(m)]
    elif k == "cover":
        n, m = g.randint(15, 35), g.randint(12, 30); C = [(0, 1, True, float(g.randint(3, 20))) for _ in range(n)]
        R = [([(j, 1.0) for j in g.sample(range(n), g.randint(3, 7))], 1.0, INF) for _ in range(m)]
    elif k == "gap":
        a, b = g.randint(3, 4), g.randint(6, 10); C = [(0, 1, True, float(g.randint(10, 50))) for _ in range(a * b)]
        W = [g.randint(5, 25) for _ in range(a * b)]
        R = [([(i * b + j, 1.0) for i in range(a)], 1.0, 1.0) for j in range(b)]
        R += [([(i * b + j, float(W[i * b + j])) for j in range(b)], -INF, float(int(0.9 * sum(W[i * b:i * b + b]) / a) + 12)) for i in range(a)]
    else:
        f, c = g.randint(4, 6), g.randint(5, 8); D = [g.randint(5, 30) for _ in range(c)]
        C = [(0, 1, True, float(g.randint(100, 400))) for _ in range(f)] + [(0, INF, False, g.randint(1, 20) + 0.5) for _ in range(f * c)]
        x = lambda i, j: f + i * c + j
        R = [([(x(i, j), 1.0) for i in range(f)], float(D[j]), INF) for j in range(c)]
        for i in range(f):
            cap = float(g.randint(40, 90)); R.append(([(x(i, j), 1.0) for j in range(c)] + [(i, -cap)], -INF, 0.0))
    return C, R

def gen(seed):
    g = random.Random(seed); return [comp(g) for _ in range(g.randint(2, 5))], g

def join(cs, g):
    C, R, o = [], [], 0
    for c, r in cs:
        C += c; R += [([(j + o, v) for j, v in t], l, u) for t, l, u in r]; o += len(c)
    p = list(range(len(C))); g.shuffle(p); q = [0] * len(p)
    for new, old in enumerate(p): q[old] = new
    R = [([(q[j], v) for j, v in t], l, u) for t, l, u in R]; g.shuffle(R)
    return [C[old] for old in p], R

def highs(C, R):
    import highspy
    h = highspy.Highs(); K = highspy.kHighsInf; e = lambda v: max(-K, min(K, v))
    for o, v in (("output_flag", False), ("mip_rel_gap", 0.0), ("mip_abs_gap", 0.0), ("threads", 1), ("time_limit", 60.0)): h.setOptionValue(o, v)
    for j, (l, u, i, c) in enumerate(C):
        h.addVar(e(l), e(u)); h.changeColCost(j, c)
        if i: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for t, l, u in R: h.addRow(e(l), e(u), len(t), [j for j, _ in t], [v for _, v in t])
    h.run(); s = h.modelStatusToString(h.getModelStatus()); return s, h.getObjectiveValue()

def one(seed):
    from enomoto_solver import Model
    cs, g = gen(seed); C, R = join(cs, g); m = Model()
    X = [m.add_variable(int if i else float, l, u) for l, u, i, _ in C]
    for t, l, u in R:
        s = sum(v * X[j] for j, v in t)
        if l == u: m.add_constraint(s == l)
        elif u == INF: m.add_constraint(s >= l)
        else: m.add_constraint(s <= u)
    m.set_objective(sum(c[3] * x for c, x in zip(C, X)), "minimize")
    r = m.solve(log=False, threads=int(os.environ.get("ENOMOTO_FC_T", "4")), mip_rel_gap=0.0, time_limit=60)
    st = getattr(r, "status", None); st = str(getattr(st, "value", st)); ob = getattr(r, "objective", None)
    print("ANS", json.dumps([st, ob]))

if __name__ == "__main__":
    if sys.argv[1] == "--one": one(int(sys.argv[2])); sys.exit()
    N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0; K = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    crash = bad = tl = ref = inf = 0
    for s in range(s0, s0 + N):
        ans = [highs(*c) for c in gen(s)[0]]
        if any(a[0] == "Infeasible" for a in ans): z = None; inf += 1
        elif all(a[0] == "Optimal" for a in ans): z = sum(a[1] for a in ans)
        else: ref += 1; continue
        for k in range(K):
            p = subprocess.run([sys.executable, __file__, "--one", str(s)], capture_output=True, text=True, errors="replace")
            a = [l for l in p.stdout.splitlines() if l.startswith("ANS ")]
            if p.returncode or not a: crash += 1; print("CRASH", s, k, p.returncode, p.stderr.strip()[-300:].replace("\n", " | "), flush=True); continue
            st, ob = json.loads(a[-1][4:]); st = st.lower()
            if "time" in st: tl += 1
            elif z is None:
                if "infeas" not in st: bad += 1; print("BAD", s, k, st, ob, "正しくは infeasible", flush=True)
            elif "optimal" not in st or abs(ob - z) > 1e-6 * max(1, abs(z)): bad += 1; print("BAD", s, k, st, ob, "正しくは", z, flush=True)
    print(f"done {N} 問 x {K} 回: 誤答 {bad} 異常終了 {crash} 時間切れ {tl} (解なし {inf}、参照なし {ref})")

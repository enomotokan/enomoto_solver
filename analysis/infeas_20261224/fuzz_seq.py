"""1 つのプロセスで似た問題を続けて解き、単独で解いた結果 (別のプロセス) と答え・道筋が一致するかを見る (求解をまたいで残る物の漏れの検査)。
    python3 fuzz_seq.py 種の数 [開始の種] [道筋も見る 1/0]
    CUT=1 を付けると、問題の間に、短い時間の上限で切った求解 (同じ寸法の別の問題と、30 列ほどの木に入る問題) を挟む (途中で終わった求解の残り物)。
種ごとに、整数列だけの等式を多めに持つ問題 P0 を作り、1 か所だけ変えた問題を並べて同じプロセスで続けて解く:
  rhs = 等式の右辺だけ、int = 列の整数性だけ、bnd = 列の境界だけ (固定を含む)、cost = 目的だけ、coef = 係数 1 つだけ、sense = 等式を不等式に。
どれも変数・行・非零の数は同じなので、係数の指紋・寸法・番地だけで照らす控えは前の問題のものを引いてしまう。
正解は HiGHS と、単独のプロセスの答え。環境変数 ENOMOTO_MIP_THREADS で並列。"""
import os, random, re, subprocess, sys
inf = float("inf")
HERE = os.path.abspath(__file__)


def gen(seed):
    g = random.Random(seed)
    n, m = g.randint(6, 24), g.randint(2, 8)
    up = [float(g.choice([1, 1, 2, 5, 20])) for _ in range(n)]
    it = [g.random() < 0.95 for _ in range(n)]
    x0 = [g.randint(0, int(u)) for u in up]
    c = [float(g.randint(-9, 9)) * g.choice([1, 1, 0.5]) for _ in range(n)]
    rows = []
    for _ in range(m):
        js = g.sample(range(n), g.randint(2, min(n, 9)))
        k = g.choice([1, 2, 3, 5])
        r = [(j, float(k * g.choice([-1, 1]) * g.randint(1, 12) + (g.random() < 0.3))) for j in js]
        a = sum(v * x0[j] for j, v in r)
        t = g.choice([0, 0, 1, 2])
        rows.append((r, a, a) if t == 0 else (r, a - g.randint(0, 9), inf) if t == 1 else (r, -inf, a + g.randint(0, 9)))
    P = [("base", up, it, c, rows)]
    eq = [i for i, r in enumerate(rows) if r[1] == r[2]]
    for _ in range(5):
        kind = g.choice(["rhs", "rhs", "int", "bnd", "cost", "coef", "sense"])
        _, u, t, d, R = P[g.randrange(len(P))]
        u, t, d, R = list(u), list(t), list(d), list(R)
        j = g.randrange(n)
        if kind in ("rhs", "sense") and not eq: kind = "cost"
        if kind == "rhs":
            i = g.choice(eq); s = float(g.choice([-3, -2, -1, 1, 2, 3])); R[i] = (R[i][0], R[i][1] + s, R[i][2] + s)
        elif kind == "sense":
            i = g.choice(eq); R[i] = (R[i][0], R[i][1], inf) if g.random() < 0.5 else (R[i][0], -inf, R[i][2])
        elif kind == "int": t[j] = not t[j]
        elif kind == "bnd": u[j] = float(g.randint(0, int(up[j])))
        elif kind == "cost": d[j] += 1.0
        else:
            i = g.randrange(m); r = list(R[i][0]); q = g.randrange(len(r)); r[q] = (r[q][0], r[q][1] + 1.0 if r[q][1] != -1.0 else 2.0); R[i] = (r, R[i][1], R[i][2])
        P.append((kind, u, t, d, R))
    return P


def highs(up, it, c, rows):
    import highspy
    h = highspy.Highs()
    for o, v in (("output_flag", False), ("mip_rel_gap", 0.0), ("threads", 1), ("time_limit", 20.0)): h.setOptionValue(o, v)
    for j, u in enumerate(up):
        h.addVar(0.0, u); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    K = highspy.kHighsInf
    for r, l, u in rows: h.addRow(max(l, -K), min(u, K), len(r), [j for j, _ in r], [v for _, v in r])
    h.run()
    return h.modelStatusToString(h.getModelStatus()).lower(), h.getInfo().objective_function_value


def dirty(seed):
    """木・再スタートに入る問題 (大 M と等式の混じった 30 列ほど)"""
    g = random.Random(10**6 + seed)
    n, m = g.randint(24, 45), g.randint(8, 16)
    x0 = [g.randint(0, 1) for _ in range(n)]
    rows = []
    for i in range(m):
        r = [(j, float(g.randint(5, 60))) for j in sorted(g.sample(range(n), n // 2))]
        a = sum(v * x0[j] for j, v in r)
        rows.append((r, a, a) if i < 2 else (r, -inf, a + g.randint(0, 9)))
    return [1.0] * n, [g.random() < 0.95 for _ in range(n)], [-float(g.randint(5, 60)) for _ in range(n)], rows


def ours(up, it, c, rows, tl=30.0):
    from enomoto_solver import Model
    M = Model()
    xs = [M.add_variable(int if i else float, 0.0, u) for u, i in zip(up, it)]
    M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in rows:
        e = sum(v * xs[j] for j, v in r)
        M.add_constraint(e == l if l == u else e >= l if l > -inf else e <= u)
    s = M.solve(threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), mip_rel_gap=0.0, time_limit=tl)
    return s.status, s.objective


def child(jobs):
    """jobs = [(種, 番号)...] を順に解く。印の行で標準エラーを区切る"""
    out, last = [], None
    for sd, k in jobs:
        if last != sd: last, P = sd, gen(sd)
        if os.environ.get("CUT") and len(jobs) > 1:
            g = random.Random(sd * 10 + k)
            ours(*P[(k + 1) % len(P)][1:], tl=g.choice([0.001, 0.003, 0.01]))
            ours(*dirty(sd * 10 + k), tl=g.choice([0.02, 0.05, 0.1, 0.2]))
        sys.stderr.flush(); os.write(2, f"@@ {sd} {k}\n".encode())
        out.append(ours(*P[k][1:]))
    os.write(2, b"@@ end 0\n")
    print(repr(out))


LEFT = {}  # ENOMOTO_MIP_STATE_DIAG=1: 前の求解が残していた欄の数


def run(jobs):
    r = subprocess.run([sys.executable, HERE, "--child", repr(jobs)], capture_output=True, text=True, errors="replace", env={**os.environ, "ENOMOTO_MIP_LOG": "1"})
    if len(jobs) > 1:
        for l in re.findall(r"STATE_DIAG: left by the previous solve: (.*)", r.stderr):
            for w in l.split(): LEFT[w] = LEFT.get(w, 0) + 1
    if r.returncode: return [("crash", r.returncode)] * len(jobs), [""] * len(jobs)
    # 道筋の行だけ (カットの周・解・前処理の大きさ・根の LP・ノード)。診断の数えはプロセスの累計のものが多いので見ない。秒は消す
    keep = re.compile(r"MIP: (cut round|new incumbent|presolve: rows|root LP|solve returned|global fixed|node diag|the root|presolve again|HNFPRE)|HNFPRE:")
    logs = ["\n".join(re.sub(r"\d+\.\d+ ?s\b|\(\d+\.\d+ ?s?\)|\d\.\d+e-\d+", "#", l) for l in s.splitlines()[1:] if keep.match(l)) for s in re.split(r"(?m)^@@ ", r.stderr)[1:-1]]
    return eval(r.stdout.splitlines()[-1], {"inf": inf, "nan": float("nan")}), logs


def same(a, b):
    a0, b0 = a[0], b[0]
    return a0 == b0 and (a0 != "optimal" or abs(a[1] - b[1]) <= 1e-6 * (1 + abs(b[1])))


if sys.argv[1] == "--child":
    child(eval(sys.argv[2])); sys.exit()
N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0
path = len(sys.argv) > 3 and sys.argv[3] == "1"
bad = badh = diff = tot = 0
for sd in range(st, st + N):
    P = gen(sd)
    seq, sl = run([(sd, k) for k in range(len(P))])
    for k, p in enumerate(P):
        tot += 1
        h = highs(*p[1:])
        if not same(seq[k], h):
            badh += 1; print("HiGHS と不一致", sd, k, p[0], "続けて", seq[k], "HiGHS", h, flush=True)
        if path or not same(seq[k], h):
            (a,), (al,) = run([(sd, k)])
            if not same(seq[k], a):
                bad += 1; print("単独と不一致", sd, k, p[0], "続けて", seq[k], "単独", a, flush=True)
            elif al != sl[k]:
                diff += 1
                x, y = al.splitlines(), sl[k].splitlines()
                i = next((i for i, (u, v) in enumerate(zip(x, y)) if u != v), min(len(x), len(y)))
                print("道筋の違い", sd, k, p[0], "| 単独:", (x[i:i + 1] or ["(終わり)"])[0][:150], "| 続けて:", (y[i:i + 1] or ["(終わり)"])[0][:150], flush=True)
if LEFT: print("残っていた欄:", dict(sorted(LEFT.items(), key=lambda t: -t[1])))
print(f"単独と不一致 {bad}、HiGHS と不一致 {badh}、道筋の違い {diff}、全 {tot}")

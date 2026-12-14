"""LATTICEK (`ENOMOTO_MIP_HNFPRE_LAT=k`) の誤答の検査: markshare 型 (等式の行・費用 0 の有界な整数列・費用の等しいスラック列) の小さな MIP を
乱数で作り、最適値を突き合わせる。整数列の箱の点が 2^17 以下なら総当たり (厳密)、それより大きければ HiGHS (mip_rel_gap 1e-9) と比べる。
形を少し崩したもの (型に当たらない: 整数列に費用・不等式の行・費用の違うスラック) も混ぜ、型に当たらない道も同じ規則で確かめる。
形の幅: 行 1〜5、整数列 6〜24 (上下限 [0,1] が主、[0,2]・[0,3]・[-1,1] も)、係数 0〜9 か 0〜99 (負も)、スラックは片側 (+1・−1)・両側・
行によってなし、下限 0 か −2〜2、上限は無限か有限、連続か整数、費用 c は 1・2.5・0.1、固定の列、目的の定数、最大化。
判定: 状態が同じで最適値が相対 1e-6 で一致し、当方の点が元の問題で許容誤差 1e-6 で実行可能で目的値が一致。HiGHS と比べた回で、HiGHS が
実行不能か当方より悪い値を言い、当方の解が元の問題を満たすなら REFBAD (比べ先の誤り) とし、誤答 (BAD) に数えない。
使い方: python fuzz_markshare.py (層は既定で入る。ENOMOTO_MIP_HNFPRE_LAT=0 で切った道も試せる) 問題数 [開始seed]。スレッド数は ENOMOTO_MIP_THREADS (既定 1)。"""
import itertools, os, random, re, sys, tempfile, time
os.environ.setdefault("ENOMOTO_MIP_THREADS", "1")
# 時間の上限なしで解くので、層の手間の上限を 5 秒分にする (既定の 600 秒分では、水準 k の大きい問題で 1 問に長くかかる。
# 上限で諦めた問題は普通の解き方に戻るので、その道も確かめられる)
os.environ.setdefault("ENOMOTO_T_MIP_HNFPRE_LAT_K_NOTL_SECS", "5")
# 層の行 (HNFPRE_LAT_K) は ENOMOTO_MIP_LOG のときだけ出る (既定化の後)。層の結果を数えるために付ける
os.environ.setdefault("ENOMOTO_MIP_LOG", "1")
import highspy
from enomoto_solver import Model
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    m = g.randint(1, 5)
    n = g.randint(6, 24)
    maxc = g.choice([9, 99, 99])
    neg = g.random() < 0.2
    lo, up, c, it = [], [], [], []
    def var(l, u, integer, cost=0.0):
        lo.append(l); up.append(u); c.append(cost); it.append(integer); return len(lo) - 1
    box = g.choice(["01", "01", "01", "mix"])
    X = []
    for _ in range(n):
        if box == "01" or g.random() < 0.6:
            X.append(var(0.0, 1.0, True))
        else:
            l, u = g.choice([(0, 2), (0, 3), (-1, 1)])
            X.append(var(float(l), float(u), True))
    A = [[g.randint(-maxc if neg else 0, maxc) for _ in range(n)] for _ in range(m)]
    # 右辺は箱の中ほど (markshare の d = ⌊Σ a / 2⌋ の形) に揺らぎを足す
    d = [sum(a * (lo[X[j]] + up[X[j]]) / 2 for j, a in enumerate(A[i])) for i in range(m)]
    d = [float(int(v // 1) + g.randint(-2, 2)) for v in d]
    rows = [[(X[j], float(A[i][j])) for j in range(n) if A[i][j] != 0] for i in range(m)]
    cost = g.choice([1.0, 1.0, 2.5, 0.1])
    kind = g.choice(["one", "one", "two", "neg", "mixed"])
    for i in range(m):
        if kind == "mixed" and g.random() < 0.25:
            continue  # スラックのない行
        sides = {"one": [1.0], "neg": [-1.0], "two": [1.0, -1.0], "mixed": g.choice([[1.0], [-1.0], [1.0, -1.0]])}[kind]
        for sg in sides:
            sl = float(g.choice([0, 0, 0, -2, -1, 1, 2]))
            su = inf if g.random() < 0.7 else sl + float(g.randint(0, 6))
            s = var(sl, su, g.random() < 0.3, cost)
            rows[i].append((s, sg))
    # 固定の列 (行に出る)
    if g.random() < 0.3:
        v = float(g.randint(0, 2))
        f = var(v, v, True, float(g.randint(0, 3)))
        i = g.randrange(m)
        rows[i].append((f, float(g.randint(1, 9))))
    rlo = list(d); rup = list(d)
    # 型を崩す (型に当たらない道の確かめ)
    brk = g.random() < 0.15
    if brk:
        w = g.choice(["intcost", "ineq", "cost"])
        if w == "intcost":
            c[X[0]] = 1.0
        elif w == "ineq":
            rup[0] = inf
        else:
            for j in range(len(c)):
                if c[j] > 0 and j not in X:
                    c[j] = cost * 2
                    break
    off = g.choice([0.0, 0.0, 0.3, -2.0])
    sense = g.choice(["minimize", "minimize", "maximize"])
    if sense == "maximize":
        c = [-v for v in c]
    return (lo, up, c, it, rows, rlo, rup, off, sense)


def brute(lp):
    """整数列の箱を総当たりし、各行のスラックは貪欲 (1 行の全単模な LP) で最小にする。箱が大きければ None。"""
    lo, up, c, it, rows, rlo, rup, off, sense = lp
    sg = -1.0 if sense == "maximize" else 1.0
    cm = [sg * v for v in c]
    nt = len(lo)
    in_rows = [0] * nt
    unit = [True] * nt
    for r in rows:
        for j, v in r:
            in_rows[j] += 1
            unit[j] = unit[j] and abs(v) == 1.0
    # スラック: 費用が正で 1 行にだけ係数 ±1 で出る列 (それ以外の列は総当たりの対象)。行の係数・右辺・境界が整数なので、
    # 整数のスラックでも貪欲の量は整数になる
    slack = {j for j in range(nt) if cm[j] > 0 and in_rows[j] == 1 and unit[j] and lo[j] != up[j]}
    free = [j for j in range(nt) if j not in slack]
    size = 1
    for j in free:
        if not it[j] and lo[j] != up[j]:
            return None
        size *= int(up[j] - lo[j]) + 1
    if size > 1 << 17:
        return None
    best = None
    rngs = [range(int(lo[j]), int(up[j]) + 1) for j in free]
    for vals in itertools.product(*rngs):
        x = dict(zip(free, vals))
        tot = sum(cm[j] * x[j] for j in free)
        ok = True
        for r, l, u in zip(rows, rlo, rup):
            a = sum(v * x[j] for j, v in r if j in x)
            sl = [(j, v) for j, v in r if j in slack]
            # 行: a + Σ σ s ∈ [l, u]。スラックは下限から、必要な向きにだけ増やす
            base = a + sum(v * lo[j] for j, v in sl)
            tot += sum(cm[j] * lo[j] for j, _ in sl)
            need_lo, need_up = l - base, u - base
            if need_lo <= 0 <= need_up:
                continue
            want = need_lo if need_lo > 0 else need_up  # 足りない量 (正なら増やす、負なら減らす)
            cand = sorted([(cm[j], j, v) for j, v in sl if v * want > 0])
            left = abs(want)
            for cc, j, v in cand:
                cap = up[j] - lo[j]
                t = min(cap, left)
                tot += cc * t
                left -= t
                if left <= 1e-12:
                    break
            if left > 1e-12:
                ok = False
                break
        if ok and (best is None or tot < best - 1e-12):
            best = tot
    if best is None:
        return ("infeasible", None)
    return ("optimal", sg * best + off)


def highs(lp):
    lo, up, c, it, rows, rlo, rup, off, sense = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("threads", 1)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.changeObjectiveOffset(off)
    h.changeObjectiveSense(highspy.ObjSense.kMaximize if sense == "maximize" else highspy.ObjSense.kMinimize)
    h.run()
    st = {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h.modelStatusToString(h.getModelStatus()), h.modelStatusToString(h.getModelStatus()))
    return st, h.getInfo().objective_function_value


LAYER = {"optimal": 0, "infeasible": 0, "gave up": 0, "none": 0}


def ours(lp):
    lo, up, c, it, rows, rlo, rup, off, sense = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)) + off, sense)
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    sys.stdout.flush()
    fd, path = tempfile.mkstemp(); saved = os.dup(2); saved1 = os.dup(1); os.dup2(fd, 2); os.dup2(fd, 1)
    try:
        s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    finally:
        sys.stdout.flush(); os.dup2(saved, 2); os.dup2(saved1, 1); os.close(saved); os.close(saved1); os.close(fd)
    log = open(path).read(); os.unlink(path)
    k = re.findall(r"HNFPRE_LAT_K: .*\((optimal|infeasible|gave up)\)", log)
    LAYER[k[-1] if k else "none"] += 1
    return s.status, s.objective, ([x.value for x in xs] if s.status == "optimal" else None)


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp[:7]
    for j in range(len(lo)):
        if x[j] < lo[j] - tol or x[j] > up[j] + tol or (it[j] and abs(x[j] - round(x[j])) > tol): return False
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if a < l - tol * (1 + abs(l)) or a > u + tol * (1 + abs(u)): return False
    return True


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = refbad = 0; nbrute = 0; t0 = time.time(); st = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        ref = brute(lp)
        exact = ref is not None
        if exact:
            nbrute += 1
            hs, ho = ref
        else:
            hs, ho = highs(lp)
        os_, oo, x = ours(lp)
        ok = hs == os_ and (hs != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
        if x is not None:
            ok = ok and feasible(lp, x) and abs(sum(cc * v for cc, v in zip(lp[2], x)) + lp[7] - oo) <= 1e-6 * (1 + abs(oo))
        st[os_] = st.get(os_, 0) + 1
        if not ok:
            better = x is not None and feasible(lp, x) and (hs == "infeasible" or (hs == "optimal" and ((oo < ho) if lp[8] == "minimize" else (oo > ho))))
            if not exact and better:
                refbad += 1
                print("REFBAD seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
            else:
                bad += 1
                if bad <= 10: print("BAD seed", seed, "ref", "brute" if exact else "highs", hs, ho, "ours", os_, oo, flush=True)
    print("bad", bad, "of", N, "refbad", refbad, "brute-force refs", nbrute, "status", st, "layer", LAYER, "time %.1f" % (time.time() - t0))

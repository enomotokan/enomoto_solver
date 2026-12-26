"""ZEROSIDE の受け渡しの fuzz: python3 fuzz_feas.py 問題数 スレッド [開始 seed]。既存の fuzz は根の前に解が出てしまい、子の解の受け取りを 1 回も試さなかったため。
解が見つけにくい等式 (係数の大きい 0-1・一般整数、点を 1 つ埋め込む) に、連続列と切り替えの行 (y <= u x) を足し、目的は乱数。HiGHS と状態・最適値を比べる。
8 問に 1 問は、等式の右辺をずらして実行不能の側も作る。版と環境変数は呼ぶ側で決める (PYTHONPATH・ENOMOTO_MIP_ZEROSIDE)。"""
import random, re, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts")); sys.argv, A = [sys.argv[0], "0"], sys.argv
import highspy
from enomoto_solver import Model
N, TH = int(A[1]), int(A[2]); S0 = int(A[3]) if len(A) > 3 else 0
def gen(seed):
    g = random.Random(seed); n = g.randint(12, 20); k = g.randint(2, 6); m = g.randint(2, 3); K = g.choice([30, 60, 120])
    lo = [0.0] * (n + k); up = [float(g.choice([1, 1, 1, 3])) for _ in range(n)] + [float(g.randint(5, 30)) for _ in range(k)]; it = [True] * n + [False] * k
    x = [float(g.randint(0, int(u))) for u in up[:n]]; rows, L, U = [], [], []
    y = []
    for i in range(k):  # y <= u x_j
        j = g.randrange(n); u = up[n + i]; rows.append([(n + i, 1.0), (j, -u)]); L.append(None); U.append(0.0); y.append(round(g.random() * min(u, u * x[j]), 1))
    for _ in range(m):
        r = [(j, float(g.randint(1, K))) for j in range(n) if g.random() < .9]; b = sum(a * x[j] for j, a in r); b += g.choice([1, -1]) if seed % 8 == 7 else 0; rows.append(r); L.append(b); U.append(b)
    r = [(n + i, 1.0) for i in range(k)]; b = sum(y); rows.append(r); L.append(b); U.append(None)
    return lo, up, [float(g.randint(-20, 20)) for _ in range(n)] + [float(g.randint(-5, 9)) for _ in range(k)], it, rows, L, U
def highs(q):
    lo, up, c, it, rows, L, U = q; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("time_limit", 30.0); I = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, L, U): h.addRow(-I if l is None else l, I if u is None else u, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()).lower(), h.getInfo().objective_function_value
def ours(q):
    lo, up, c, it, rows, L, U = q; M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]; M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in zip(rows, L, U):
        e = sum(a * xs[j] for j, a in r)
        if l == u: M.add_constraint(e == l)
        elif l is not None: M.add_constraint(e >= l)
        else: M.add_constraint(e <= u)
    r = M.solve(time_limit=60.0, mip_rel_gap=1e-9, threads=TH); return r.status, r.objective
bad = skip = 0; cnt = {}; T = {"始め": "ZEROSIDE: started", "子の解": ", solution true, ", "受け取り": "ZEROSIDE: solution accepted true", "受け取らず": "ZEROSIDE: solution accepted false", "子が実行不能": "child Infeasible"}; tot = dict.fromkeys(T, 0)
for s in range(S0, S0 + N):
    q = gen(s); hs, hz = highs(q)
    with tempfile.TemporaryFile("w+") as f:  # 標準エラーのログから子の動きを数える
        sys.stderr.flush(); keep = os.dup(2); os.dup2(f.fileno(), 2)
        try: st, z = ours(q)
        finally: os.dup2(keep, 2); os.close(keep)
        f.seek(0); t = f.read()
    for k, v in T.items(): tot[k] += t.count(v)
    if hs not in ("optimal", "infeasible") or st not in ("optimal", "infeasible"): skip += 1; continue
    cnt[st] = cnt.get(st, 0) + 1
    if hs != st or st == "optimal" and abs(z - hz) > 1e-5 * max(1, abs(hz)): bad += 1; print("BAD", s, hs, hz, st, z, flush=True)
print("bad", bad, "of", N, "飛ばした", skip, cnt, tot)

"""BALCUT の突き合わせ: つり合いの等式と同時に使えない組を持つ小さい問題を、整数列の全列挙 (連続列は 1 組ずつ LP) と比べる。
python3 fuzz.py 件数 開始の種 スレッド数    環境変数はそのまま渡る (根の前の LCG が先に解いてしまうので ENOMOTO_MIP_ROOTLCG=0、前処理も切る)。3 件に 1 件は連続列つき。最後に、カットが出た件数も出す"""
import os, random, sys, tempfile, time
import numpy as np, highspy
from enomoto_solver import Model
os.environ.setdefault("ENOMOTO_MIP_LOG", "1"); INF = float("inf"); K = highspy.kHighsInf
def gen(g, cont):
    nn = g.randint(2, 5); n = g.randint(8, 10) if cont else g.randint(15, 18); it = [True] * n; lo = [0.0] * n; up = [1.0] * n; c = [float(g.randint(-12, 6)) for _ in range(n)]
    for j in range(n):
        if g.random() < .1: lo[j] = float(g.randint(-1, 1)); up[j] = lo[j] + 2.0
    R, L, U = [], [], []; add = lambda r, l, u: (R.append(r), L.append(l), U.append(u)); T = [g.randrange(nn) for _ in range(n)]; H = [g.randrange(nn) for _ in range(n)]
    if cont:   # 連続の流れ f <= M z、つり合いに入る
        for e in range(g.randint(1, 3)):
            z = g.randrange(n); lo[z], up[z] = 0.0, 1.0; M = float(g.randint(1, 3)); lo.append(0.0); up.append(M); c.append(round(g.uniform(-6, 6), 1)); it.append(False); T.append(g.randrange(nn)); H.append(g.randrange(nn)); add([(z, -M), (len(lo) - 1, 1.0)], -INF, 0.0)
    N = len(lo); x0 = [float(g.randint(int(lo[j]), int(up[j]))) if it[j] else 0.0 for j in range(N)]   # 埋め込む実行可能解 (20 件に 1 件は外す)
    if g.random() < .05: x0 = None
    co = [1.0 if g.random() < .8 or not it[j] else float(g.randint(2, 3)) for j in range(N)]
    for v in range(nn):
        r = [(j, co[j] * ((H[j] == v) - (T[j] == v))) for j in range(N) if (H[j] == v) != (T[j] == v)]
        if len(r) > 2: b = float(g.choice([0, 0, 0, 1, -1])) if x0 is None or g.random() < .02 else sum(a * x0[j] for j, a in r); add(r, b, b)
        I = [j for j in range(N) if H[j] == v and H[j] != T[j]]; O = [j for j in range(N) if T[j] == v and H[j] != T[j]]
        for i in I:
            for o in O:
                if it[i] and it[o] and lo[i] == lo[o] == 0 and up[i] == up[o] == 1 and (x0 is None or x0[i] + x0[o] < 2) and g.random() < .7: add(sorted([(i, 1.0), (o, 1.0)]), -INF, 1.0)
    for _ in range(g.randint(1, 3)):
        J = sorted(g.sample([j for j in range(N) if it[j]], g.randint(3, 6))); a = [float(g.randint(1, 9)) for _ in J]; add(list(zip(J, a)), -INF, max(float(int(sum(a) * g.uniform(.3, .7))), sum(v * x0[j] for j, v in zip(J, a)) if x0 else 0.0))
    return lo, up, c, it, R, L, U
def brute(q):
    lo, up, c, it, R, L, U = q; I = [j for j in range(len(lo)) if it[j]]; C = [j for j in range(len(lo)) if not it[j]]
    X = np.stack([v.ravel() for v in np.meshgrid(*[np.arange(int(lo[j]), int(up[j]) + 1, dtype=np.float32) for j in I], indexing="ij")], 1); z = X @ np.array([c[j] for j in I], np.float32); ok = np.ones(len(X), bool); act = []
    for r, l, u in zip(R, L, U):
        d = dict(r); a = X @ np.array([d.get(j, 0.0) for j in I], np.float32); mn = sum(min(d.get(j, 0) * lo[j], d.get(j, 0) * up[j]) for j in C); mx = sum(max(d.get(j, 0) * lo[j], d.get(j, 0) * up[j]) for j in C); ok &= (a + mn <= u + 1e-9) & (a + mx >= l - 1e-9); act.append(a)
    if not C: return float(z[ok].min()) if ok.any() else None
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    for j in C: h.addVar(lo[j], up[j]); h.changeColCost(h.getNumCol() - 1, c[j])
    k = {j: t for t, j in enumerate(C)}; rows = [t for t, r in enumerate(R) if any(j in k for j, _ in r)]
    for t in rows: w = [(k[j], a) for j, a in R[t] if j in k]; h.addRow(-K, K, len(w), [j for j, _ in w], [a for _, a in w])
    best = None
    for s in np.flatnonzero(ok):
        for i, t in enumerate(rows): h.changeRowBounds(i, L[t] - act[t][s] if L[t] > -INF else -K, U[t] - act[t][s] if U[t] < INF else K)
        h.run(); st = h.getModelStatus()
        if st == highspy.HighsModelStatus.kOptimal: v = float(z[s]) + h.getInfo().objective_function_value; best = v if best is None else min(best, v)
        else: assert st == highspy.HighsModelStatus.kInfeasible, st
    return best
def ours(q, th):
    lo, up, c, it, R, L, U = q; M = Model(); x = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]; M.set_objective(sum(a * v for a, v in zip(c, x)))
    for r, l, u in zip(R, L, U): e = sum(a * x[j] for j, a in r); M.add_constraint(e == l if l == u else e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=th); return s.status, s.objective
if __name__ == "__main__":
    N, a, th = map(int, sys.argv[1:4]); f = tempfile.TemporaryFile(); keep = os.dup(2); os.dup2(f.fileno(), 2); n = bad = inf = fired = cuts = 0; t0 = time.time()
    for s in range(a, a + N):
        g = random.Random(s); q = gen(g, s % 3 == 0); f.seek(0); f.truncate(); st, o = ours(q, th); f.seek(0); k = sum(int(l.split()[2]) for l in f.read().decode("utf8", "replace").splitlines() if l.startswith("MIP: BALCUT: ")); fired += k > 0; cuts += k
        if not k and s % 20: continue   # 全列挙は、カットが出た問題と、出なかった問題の 20 件に 1 件
        n += 1; z = brute(q); inf += z is None
        if not (st == "infeasible" if z is None else st == "optimal" and abs(o - z) <= 1e-6 * (1 + abs(z))): bad += 1; print("BAD", s, z, st, o, flush=True)
    os.dup2(keep, 2); print(f"T{th} 種 {a}〜{a + N - 1}: 解いた {N}、列挙と比べた {n}、誤り {bad}、実行不能 {inf}、カットが出た問題 {fired} (のべ {cuts} 本)、{time.time() - t0:.0f} 秒")

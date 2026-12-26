"""30n20b8 の根で VI が固定した列が、1 列のプロービングで残る訳の切り分け。python3 vi_why.py 置き場所 vi.so 問題
1) プロービングを、見つけたものを入れながら不動点まで巡回したとき、VI の固定が全部出るか・その手間  2) 使う関係を減らした版 (含意なし・組なし)  3) 例を 1 つ"""
import os, sys, time
os.environ["VI_ROOT"] = "1"; os.environ["VI_NOCUT"] = "1"; HERE = os.path.dirname(os.path.abspath(__file__)); D, SO, P = sys.argv[1:4]; sys.argv = ["vi.py", D, SO, "0"]
src = open(HERE + "/vi.py").read().replace('    R["cuts_solution"] = cutsol\n', '    globals()["GOT"] = (L, U, RT, I, E, IB, ss, cl, vl, rhs, l0, u0, C, V); return R\n').replace('"time_limit", 60.0)', '"time_limit", 1.0)', 1); G = {"__file__": HERE + "/vi.py", "__name__": "x"}; exec(compile(src, "vi.py", "exec"), G); R = G["one"](P)
import numpy as np
L0, U0, RT, I, E, IB, ss, cl, vl, rhs, l0, u0, C, V = G["GOT"]; lib = G["lib"]; n = len(I); B = (I == 1) & (l0 == 0) & (u0 == 1); a, b = RT["rows"]; VF = B & (L0 < U0) & (a == b); VO = ~B & ((a > L0 + 1e-6) | (b < U0 - 1e-6)); print("VI: 固定", VF.sum(), "0-1 以外で締まる列", VO.sum(), "手間", R["root_rows"]["vi"], flush=True)
def init(e, i): lib.init(n, len(rhs), np.array(ss, np.int32), np.concatenate(cl).astype(np.int32), np.concatenate(vl).astype(float), np.array(rhs, float), I, len(e), np.ascontiguousarray(np.array(e, np.int32).reshape(-1, 2)), len(i), np.ascontiguousarray(np.array([q[:3] for q in i], np.int32).reshape(-1, 3)), np.array([q[3] for q in i], float), l0, u0)
def run(l, u, seed, how, cap=4 * 10**8): l, u = l.copy(), u.copy(); out = np.zeros(4, np.int64); return bool(lib.run(l, u, len(seed), np.array(seed, np.int32), how, cap, out)), l, u, int(out[0])
def probe(name, now):  # now: 見つけたものをその場で入れるか。巡回は何も出なくなるまで
    ok, l, u, w = run(l0, u0, np.zeros(0, int), 0); T = w; t = time.time(); hist = []
    for r in range(30):
        s0 = (l.copy(), u.copy()); 
        for q in np.flatnonzero(B & (l < u)):
            if l[q] == u[q]: continue
            z = []
            for v in (0.0, 1.0): x, y = l.copy(), u.copy(); x[q] = y[q] = v; g, x, y, w = run(x, y, [q], 0); T += w; z.append((x, y) if g else None)
            if z[0] is None and z[1] is None: print("矛盾"); return
            x, y = (np.minimum(z[0][0], z[1][0]), np.maximum(z[0][1], z[1][1])) if z[0] and z[1] else (z[0] or z[1])
            ch = np.flatnonzero((x > l + 1e-6) | (y < u - 1e-6))
            if len(ch): g, l, u, w = run(np.maximum(l, x), np.minimum(u, y), ch, 0); T += w
        hist.append((int((VF & (l == u)).sum()), int((B & (L0 < U0) & (l == u)).sum()), T))
        print(name, "巡", r + 1, "VI の固定のうち", hist[-1][0], "固定の全部", hist[-1][1], "0-1 以外で VI ほど締まった列", int((VO & (l >= a - 1e-6) & (u <= b + 1e-6)).sum()), "手間 %.2e" % T, "秒 %.0f" % (time.time() - t), flush=True)
        if not (np.any(l > s0[0] + 1e-6) or np.any(u < s0[1] - 1e-6)): break
init(E, IB); probe("行+組+含意", True); init([], IB); probe("行+含意", True); init(E, []); probe("行+組", True)
init(E, IB)
# 例: 仮定から表と含意だけを 1 段使い、1 本の行が破れる最も短いもの
adj, imp = {}, {}
for x, y in E: adj.setdefault(x, []).append(y); adj.setdefault(y, []).append(x)
for j, lit, up, bd in IB: imp.setdefault(lit, []).append((j, up, bd))
best = []; rows = [(cl[k], vl[k], rhs[k]) for k in range(len(rhs) - 1)]; ok, L, U, _ = run(l0, u0, np.zeros(0, int), 0)
for q in np.flatnonzero(VF):
    lit = 2 * q + (1 if a[q] == 1 else 0); x, y = L.copy(), U.copy(); x[q] = y[q] = 1 - a[q]
    for k in adj.get(lit, ()): x[k // 2] = y[k // 2] = k & 1
    for j, up, bd in imp.get(lit, ()):
        if up: y[j] = min(y[j], bd)
        else: x[j] = max(x[j], bd)
    for k, (c, v, r) in enumerate(rows):
        m0 = float(v @ np.where(v > 0, L[c], U[c])); m1 = float(v @ np.where(v > 0, x[c], y[c]))
        if m1 > r + 1e-5 * max(1, abs(r)): best.append((int(((x[c] != L[c]) | (y[c] != U[c])).sum()), len(c), int(q), k, m0, m1, r)); 
print("1 段で説明できる列", len({z[2] for z in best}), "/", int(VF.sum()))
for _, ln, q, k, m0, m1, r in sorted(best)[:2]:
    lit = 2 * q + (1 if a[q] == 1 else 0); c, v, _ = rows[k]; print(f"例: x{q}={1 - a[q]:.0f} と仮定。行 {k} (長さ {ln}): 最小活動量 {m0} → {m1} > 右辺 {r}")
    for j, w in zip(c, v):
        r1 = "組" if any(z // 2 == j for z in adj.get(lit, ())) else ""; r2 = [(("≤" if up else "≥"), bd) for jj, up, bd in imp.get(lit, ()) if jj == j]
        print("   ", w, f"x{j}", "整数" if I[j] else "連続", (L[j], U[j]), "自分" if j == q else r1, r2)

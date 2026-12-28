"""2 段・3 段の和集合と、斜めの向きの締めで control30-3-2-3 の x(30) の下限がいくつになるかの机上計算 (HEAD5 の依頼): python3 -I desk.py <mps>
A が全部正なので下限だけを追う。手間は「2×2 の行列とベクトルの掛け算」の回数で数える"""
import itertools, re, sys, time
sec = None; A = {}; X0 = {}; col = {}; BO = {}; rhs = {}
for l in open(sys.argv[1]):
    if l[0] != " ": sec = l.split()[0]; continue
    w = l.split()
    if sec == "COLUMNS" and "MARKER" not in l: [col.setdefault(w[0], {}).__setitem__(r, float(a)) for r, a in zip(w[1::2], w[2::2])]
    if sec == "RHS": [rhs.__setitem__(r, float(a)) for r, a in zip(w[1::2], w[2::2])]
for i in (1, 2): r = f"Initilization({i})"; X0[i - 1] = rhs[r] / col[f"x(0,{i})"][r]
for t in range(1, 31):
    for k in (1, 2, 3): A[t, k - 1] = [[-col[f"v({t},{k},{j})"].get(f"Link2({t},{i})", 0.0) / col[f"x({t},{i})"][f"Link2({t},{i})"] for j in (1, 2)] for i in (1, 2)]
x0 = (X0[0], X0[1]); mul = lambda B, x: (B[0][0] * x[0] + B[0][1] * x[1], B[1][0] * x[0] + B[1][1] * x[1])
print("x0", x0, "| A(1,k)", [A[1, k] for k in range(3)], "| 時刻で同じ", all(A[t, k] == A[1, k] for t in range(1, 31) for k in range(3)), "| A の最小", min(a for B in A.values() for r in B for a in r))
def pareto(S):
    o = []; b = float("inf")
    for p in sorted(set(S)):
        if p[1] < b: o.append(p); b = p[1]
    return o
def hull(S):  # 左下の凸包 (目的の係数が正の向きだけ)
    h = []
    for p in pareto(S):
        while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0: h.pop()
        h.append(p)
    return h
S = [x0]; H = [[x0]]; EX = [x0]; n = m = 0; t0 = time.time()
for t in range(1, 31): S = pareto([mul(A[t, k], p) for k in range(3) for p in S]); m = max(m, len(S)); EX.append((min(p[0] for p in S), min(p[1] for p in S)))
print(f"厳密 (優越される点だけ捨てた列挙): 目的 {min(a + b for a, b in S):.6f}、点の最大 {m}")
hm = 0
for t in range(1, 31): n += 3 * len(H[-1]); H.append(hull([mul(A[t, k], p) for k in range(3) for p in H[-1]])); hm = max(hm, len(H[-1]))
print(f"凸包を伝える (向き全部): 目的 {min(a + b for a, b in H[30]):.6f}、頂点の最大 {hm}、掛け算 {n} 回、{time.time() - t0:.3f} 秒")
print("\n| 続ける時刻 m | 場合の数 | 目的の下限 (列ごとの下限の和) | 目的の向きも最後の窓で場合分け | 残りの差のうち埋まる割合 | x(30) の下限 | 掛け算 (重なりを使う) |\n|---|---|---|---|---|---|---|")
best = min(a + b for a, b in S); base = None; LB = {}
for m in range(1, 9):
    L = [x0]; w = 0
    for t in range(1, 31):
        P = [L[max(0, t - m)]]
        for s in range(max(0, t - m) + 1, t + 1): w += 3 * len(P); P = [mul(A[s, k], p) for k in range(3) for p in P]
        L.append((min(p[0] for p in P), min(p[1] for p in P)))
    o = sum(L[30]); d = min(a + b for a, b in P); base = base if base is not None else o; LB[m] = L; print(f"| {m} | {3 ** m} | {o:.4f} | {d:.4f} | {(d - base) / (best - base):.0%} | ({L[30][0]:.4f}, {L[30][1]:.4f}) | {w} |")
import math
print("\n| 向きの数 (0〜90 度を等分、列の 2 本を含む) | 目的の下限 | 埋まる割合 | 小さい LP の数 |\n|---|---|---|---|")
def smin(D, s, d):  # min d·x、x が全部の D_i·x ≥ s_i を満たす (2 列、d ≥ 0): 隣り合う 2 本の行の交点を全部試す
    v = -1e300; b = -1e300
    for i in range(len(D)):
        for j in range(i, len(D)):
            a, e = D[i], D[j]; q = a[0] * e[1] - a[1] * e[0]
            if abs(q) < 1e-14: continue
            u, z = (d[0] * e[1] - d[1] * e[0]) / q, (a[0] * d[1] - a[1] * d[0]) / q  # d = u a + z e (双対)
            if u >= -1e-12 and z >= -1e-12: b = max(b, u * s[i] + z * s[j])
    return b
for nd in (2, 3, 5, 9, 17):
    D = [(math.cos(math.pi / 2 * i / (nd - 1)), math.sin(math.pi / 2 * i / (nd - 1))) for i in range(nd)]; D[0], D[-1] = (1.0, 0.0), (0.0, 1.0); s = [d[0] * x0[0] + d[1] * x0[1] for d in D]
    T = lambda t, k, d: (A[t, k][0][0] * d[0] + A[t, k][1][0] * d[1], A[t, k][0][1] * d[0] + A[t, k][1][1] * d[1])
    for t in range(1, 30): s = [min(smin(D, s, T(t, k, d)) for k in range(3)) for d in D]
    o = min(smin(D, s, T(30, k, (1.0, 1.0))) for k in range(3)); print(f"| {nd} | {o:.4f} | {(o - base) / (best - base):.0%} | {29 * 3 * nd + 3} |")
print("\n| 時刻 t | 厳密な下限 x1, x2 | m=1 ÷ 厳密 | m=2 | m=3 |\n|---|---|---|---|---|")
for t in (1, 2, 3, 5, 8, 10, 15, 20, 25, 30): print(f"| {t} | {EX[t][0]:.4f}, {EX[t][1]:.4f} | " + " | ".join(f"{LB[m][t][0] / EX[t][0]:.3f}, {LB[m][t][1] / EX[t][1]:.3f}" for m in (1, 2, 3)) + " |")

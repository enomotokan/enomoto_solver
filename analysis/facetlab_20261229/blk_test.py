"""blk.py の検算: 小さい乱数の 0-1 の問題で、点を全部並べる道と、最適化を解いて点を作る道の距離が合うか。python3 blk_test.py 件数"""
import sys, tempfile, os
from blk import *
from hull import lift
rng = np.random.default_rng(1); d = tempfile.mkdtemp(); bad = nout = lost = q2 = 0; N = int(sys.argv[1])
for t in range(N):
    n = 8; m = 4; A = rng.integers(0, 12, (m, n)) * (rng.random((m, n)) < .8); A[2] = rng.random(n) < .4; b = np.maximum(1, A.sum(1) // 2); b[2] = 1
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    for j in range(n): h.addCol(-float(rng.integers(1, 20)), 0, 1, 0, [], [])
    for i in range(m): c = np.flatnonzero(A[i]); h.addRow(-INF, float(b[i]), len(c), c.astype(np.int32), A[i][c].astype(float))
    h.run(); x = np.array(h.getSolution().col_value)
    for j in range(n): h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    h.writeModel(f"{d}/t@0.mps"); np.savetxt(f"{d}/t@0_x.txt", x); s = Inst(d, "t"); B = Block(s, [0, 1]); 
    if os.environ.get("V"): print(x, B.k, len(B.L), s.kind)
    if B.k == 0: continue
    r1 = B.dist(); p = B.points(); B.points = lambda: None; r2 = B.dist()
    if r1[0] != r2[0] or abs(r1[1] - r2[1]) > .05 * max(r1[1], 1e-5): bad += 1; print(t, r1[:2], r2[:2])
    if os.environ.get("V"): print(r1, p, B.xs, B.L)
    if r1[0] == "out":
        nout += 1
        # 持ち上げた式が、元の問題の全部の 0-1 の点を残し、LP 解を切るか
        s.CA = [[i for i, (c, v) in enumerate(s.R) if j in c] for j in range(n)]; B.auxon = True; u = lift(B, r2[2], r2[3]); Q = ((np.arange(1 << n)[:, None] >> np.arange(n)) & 1).astype(float); Q = Q[(Q @ A.T <= b + 1e-9).all(1)]; g = np.zeros(n); g[list(u[0])] = list(u[0].values())
        if (Q @ g > u[1] + 1e-6).any(): bad += 1; print("解を切った", t)
        lost += g @ s.x <= u[1] + 1e-9
        u = lift(B, r2[2], r2[3], 0.0 if t % 2 else 0.004); 
        if u: g = np.zeros(n); g[list(u[0])] = list(u[0].values()); q2 += 1; bad += bool((Q @ g > u[1] + 1e-6).any())
        if (p @ r2[2] > r2[3] + 1e-6).any() or r2[2] @ B.xs <= r2[3]: bad += 1; print("切った", t)
print("件数", N, "外", nout, "誤り", bad, "緩めで切れなくなった", lost, "時間切れの持ち上げ", q2)

"""balc.so が出すカットを、小さい乱数の混合整数問題で反例探し: max (カットの左辺) を MIP で解き、右辺を越えたら誤り。python3 balfuzz.py balc.so 種 件数
0-1・一般整数・連続 (変数の上限の行つき)、0 でない下限、定数つきの行、片側・両側の行、大 M の行を混ぜる"""
import sys, tempfile, ctypes as C
from balloop import *
lib = C.CDLL(sys.argv[1]); rng = np.random.default_rng(int(sys.argv[2])); d = tempfile.mkdtemp(); bad = cuts = hit = big = 0; N = int(sys.argv[3]); kinds = {}
for t in range(N):
    n = int(rng.integers(5, 11)); ty = rng.choice(3, n, p=[.6, .2, .2]); lb = np.where(ty == 0, 0, rng.integers(-2, 3, n) * (rng.random(n) < .5)).astype(float); ub = np.where(ty == 0, 1, lb + rng.integers(1, 6, n)).astype(float); ub[(ty == 2) & (rng.random(n) < .3)] = INF
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); c = rng.integers(-9, 10, n).astype(float); c = np.where((ub == INF) & (c < 0), 1, c)
    for j in range(n): h.addCol(c[j], lb[j], ub[j], 0, [], [])
    def row(l, u, w): k = np.flatnonzero(w); h.addRow(l, u, len(k), k.astype(np.int32), w[k].astype(float))
    for _ in range(rng.integers(1, 3)):   # つり合いの行
        w = rng.choice([-1, 0, 1], n) * (1 if rng.random() < .5 else rng.integers(1, 5, n)) * (1 if rng.random() < .7 else .5); b = float(rng.integers(-2, 3)) if rng.random() < .4 else 0.0; q = rng.integers(3); row(-INF if q == 0 else b, INF if q == 1 else b, w)
    B = np.flatnonzero(ty == 0)
    for _ in range(rng.integers(2, 7)):   # 矛盾
        if len(B) >= 2: i, j = rng.choice(B, 2, replace=False); w = np.zeros(n); w[i] = w[j] = 1; row(-INF, 1, w)
    for j in np.flatnonzero(ty):
        if len(B) and rng.random() < .7: w = np.zeros(n); w[j] = 1; z = rng.choice(B); u = min(ub[j], lb[j] + 5); w[z] = -(u - lb[j]) if rng.random() < .7 else (u - lb[j]); row(-INF, lb[j] if w[z] < 0 else u, w)
    if rng.random() < .5: w = rng.integers(-6, 7, n) * (rng.random(n) < .5); row(-INF, float(rng.integers(0, 9)), w.astype(float))
    h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: continue
    x = np.array(h.getSolution().col_value); 
    for j in range(n):
        if ty[j] < 2: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    h.changeObjectiveSense(highspy.ObjSense.kMinimize); f = f"{d}/t@0"; h.writeModel(f + ".mps"); np.savetxt(f + "_x.txt", x); s = Inst(d, "t"); hit += 1; M = []
    for k in (0, 1): M += sep(lib, s, x, k, 5)[0]
    cuts += len(M); big += sum((v > 0).sum() > 1 for c0, v, u, i in M); h.changeObjectiveSense(highspy.ObjSense.kMaximize); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 1e-7)
    for c0, v, u, i in M:
        g = np.zeros(n); g[c0] = v; h.changeColsCost(n, np.arange(n, dtype=np.int32), g); h.clearSolver(); h.run(); st = h.getModelStatus(); kinds[str(st)] = kinds.get(str(st), 0) + 1
        if st == highspy.HighsModelStatus.kOptimal and h.getInfo().objective_function_value > u + 1e-5 or "nbounded" in str(st): bad += 1; print("誤り", t, f, c0, v, u, i, h.getInfo().objective_function_value); h.writeModel(f"{d}/bad{bad}.mps")
print("問題", hit, "カット", cuts, "S が 2 列以上", big, "誤り", bad, kinds)

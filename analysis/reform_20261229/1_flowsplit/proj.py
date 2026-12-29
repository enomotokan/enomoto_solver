"""形 (c): 書き換えた LP の双対から、元の列だけのカットを網ごとに作る。python proj.py 問題 出力先フォルダ [lp 秒]
書き出し: 名前_cut.mps (元 + カット)、名前_ext.mps (元 + 列と行)。カットは、足した行を双対の値で足し合わせ、足した列の係数を下限 0 で落としたもの"""
import sys; from fsplit import *
def project(a, rows, y, n):
    """行の組 rows (上限・下限つき) を y (≤ の向きなら y ≤ 0、≥ なら y ≥ 0 の双対) で足す → Σ c x ≥ r。足した列 (番号 ≥ n、下限 0) の係数は、負なら c f ≥ r の左に残るので 0 以下であることを要る: 正の分は 0 にできないので右へ (誤差だけ)"""
    c = collections.defaultdict(float); r = 0.0
    for (T, lo, up), w in zip(rows, y):
        if abs(w) < 1e-9: continue
        b = lo if w > 0 else up
        if abs(b) > INF: continue
        r += w * b
        for j, x in T: c[j] += w * x
    e = max((v for j, v in c.items() if j >= n), default=0.0)  # f の係数は ≤ 0 のはず (ここは誤差)
    return {j: v for j, v in c.items() if j < n and abs(v) > 1e-9}, r, e
if __name__ == "__main__":
    p, out = sys.argv[1], sys.argv[2]; tl = float(sys.argv[3]) if len(sys.argv) > 3 else 60
    h, a, R, sw, NN = scan(p); n = a["n"]; best = None
    for s in (1, -1):
        Ps = plans(a, R, sw, NN, s)
        if not Ps or ncol(Ps) > 1.5e6: continue
        nc, B = n, []
        for P in Ps: k, r = block(a, P, None, nc); nc += k; B.append(r)
        g = highspy.Highs(); g.setOptionValue("output_flag", False); lp = h.getLp(); lp.integrality_ = []; g.passModel(lp); g.addVars(nc - n, np.zeros(nc - n), np.full(nc - n, highspy.kHighsInf)); addrows(g, [r for b in B for r in b])
        g.setOptionValue("time_limit", tl); g.run(); v = g.getInfo().objective_function_value; print(p, s, "ext LP", v, g.modelStatusToString(g.getModelStatus()), round(g.getRunTime(), 2), "cols", nc)
        y = np.array(g.getSolution().row_dual)[a["m"]:]; sg = 1.0; q = 0; C = []
        for b in B:
            c, r, e = project(a, b, sg * y[q:q + len(b)], n); q += len(b)
            if c: C.append((c, r)); 
            if e > 1e-6: print("  f の係数の誤差", e)
        g2 = highspy.Highs(); g2.setOptionValue("output_flag", False); g2.passModel(h.getLp()); addrows(g2, [(list(c.items()), r - 1e-7 * abs(r), highspy.kHighsInf) for c, r in C])
        l2 = lpval(g2); print("   カット", len(C), "本 長さ", [len(c) for c, _ in C][:8], "LP", l2[0], round(l2[2], 2))
        if best is None or v > best[0]: best = (v, g2, Ps)
    best[1].writeModel(f"{out}/{p}_cut.mps"); extended(h, a, best[2], relax=False).writeModel(f"{out}/{p}_ext.mps")

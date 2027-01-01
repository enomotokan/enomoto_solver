"""D の伸びの検算: 根の節で D の候補の小さい側が最良のものを、別に組んだ LP (pool.mps の全部の行 + 離接の行、打ち切り値なし、内点法 + 交差) で解き直す。python3 chk_d.py <問題> [本数=2]"""
import sys
p = sys.argv[1]; k_ = int(sys.argv[2]) if len(sys.argv) > 2 else 2; pre = f"/home/user/treecnt_dump/{p}_t0"
src = open("gub.py").read().split("\nROOTB = h.getBasis(); base")[0]; sys.argv = ["gub.py", p, pre, "/dev/null", "mix", "1", "200"]; exec(src)
bas = h.getBasis(); S = h.getSolution(); x = np.array(S.col_value); D = disj(x, lo0, up0)[:20]; E = []
for dp, k, d in D: E.append((probe(z0, d, bas, lo0, up0, n), dp, d))
E.sort(key=lambda e: -min(e[0]))
for g, dp, d in E[:k_]:
    J, w = d[2]; r = []
    for a, b in ((-INF, math.floor(d[3])), (math.ceil(d[3]), INF)):
        q = highspy.Highs(); q.silent(); q.readModel(pre + "_pool.mps"); l = q.getLp(); l.integrality_ = []; q.passModel(l)
        for o, v in dict(solver="ipm", threads=1, presolve="on", time_limit=300.0).items(): q.setOptionValue(o, v)
        q.addRow(a, b, len(J), np.asarray(J, np.int32), np.asarray(w, float)); q.run(); s = q.getModelStatus()
        r.append((q.modelStatusToString(s), round((q.getInfo().objective_function_value - z0) / GAP * 100, 3)))
    print(p, "列", len(J), "係数の最大", int(np.abs(w).max()), "左辺", round(d[3], 4), "深さ", round(dp, 4), "台本 %", [round(100 * v / GAP, 3) for v in g], "検算 %", r, flush=True)

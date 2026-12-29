"""形 (c'): 網ごとの小さい分離 LP (今の点 x* の流れの中で k に届けられる量の最大化) を、右辺だけ差し替えて解き直すカットのループ。python netsep.py 問題 向き 深さ 上限秒"""
import sys; from fsplit import *
p, s, T, tl = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]); h, a, R, sw, NN = scan(p); n = a["n"]; H = highspy.kHighsInf
M = highspy.Highs(); M.setOptionValue("output_flag", False); lp = h.getLp(); lp.integrality_ = []; M.passModel(lp); M.run(); S = []
for P in plans(a, R, sw, NN, s, T):
    nc, rows = block(a, P, None, n); f = highspy.Highs(); f.setOptionValue("output_flag", False); f.addVars(nc, np.zeros(nc), np.full(nc, H)); rr = []
    for q, (t, lo, up) in enumerate(rows):
        xs = [(j, v) for j, v in t if j < n]; fs = [(j - n, v) for j, v in t if j >= n]
        if lo == up and lo > 0: f.addVar(0, lo); c = f.getNumCol() - 1; f.changeColCost(c, 1.0); fs.append((c, 1.0))  # 届かない量
        rr.append((xs, fs, lo, up))
    addrows(f, [(fs, lo, up) for _, fs, lo, up in rr]); S.append((f, rr, nc))
t0 = time.time(); k = nct = 0; tm = ts = 0.
while time.time() - t0 < tl:
    x = np.array(M.getSolution().col_value); C = []; t1 = time.time()
    for f, rr, nc in S:
        ix = [q for q, r in enumerate(rr) if r[0]]; sh = [sum(v * x[j] for j, v in rr[q][0]) for q in ix]
        f.changeRowsBounds(len(ix), np.array(ix, np.int32), np.array([rr[q][2] - b if rr[q][2] > -1e29 else -H for q, b in zip(ix, sh)]), np.array([rr[q][3] - b for q, b in zip(ix, sh)])); f.run()
        if f.getInfo().objective_function_value < 1e-6: continue
        y = f.getSolution().row_dual; c = collections.defaultdict(float); r = 0.
        for (xs, fs, lo, up), w in zip(rr, y):
            if abs(w) < 1e-10: continue
            r += w * (lo if w > 0 else up)
            for j, v in xs: c[j] += w * v
        C.append(({j: v for j, v in c.items() if abs(v) > 1e-10}, r))
    ts += time.time() - t1; k += 1
    if not C: break
    t1 = time.time(); addrows(M, [(list(c.items()), r, H) for c, r in C]); M.run(); nct += len(C); tm += time.time() - t1
    if k in (1, 2, 5, 10, 20, 40, 80, 160): print(p, "T", T, "周", k, "カット", nct, "平均の長さ", round(sum(len(c) for c, _ in C) / len(C), 1), "LP", round(M.getInfo().objective_function_value, 2), "分離", round(ts, 2), "LP 秒", round(tm, 2), flush=True)
print(p, "T", T, "終わり 周", k, "カット", nct, "LP", M.getInfo().objective_function_value, "分離", round(ts, 2), "LP 秒", round(tm, 2))

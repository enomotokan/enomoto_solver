"""行の和で分枝する LP だけの分枝限定 (上限の見積もり)。集合詰め・分割の行の和 s = Σx (0 か 1) が小数の行を候補に、両側の LP を解いて積の点数で選ぶ (強分枝、候補は 0.5 に近い順に K 本)。
候補の行の和が全部整数になった葉は「残り」に数える (そこから先は列の分枝が要る)。
python3 rowbranch.py 問題 打ち切り値(これ以上は要らない) 秒 K [列で分枝=c] [行の最小の長さ]"""
import sys, heapq, time
from mlib import *
p, cut, tl, K = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]); mode = sys.argv[5] if len(sys.argv) > 5 else "r"; ml = int(sys.argv[6]) if len(sys.argv) > 6 else 3
h = load(p); a = arrays(h); R = rows_of(a); B = (a["integ"] == 1) & (a["ub"] <= 1)
g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); lp = h.getLp(); lp.integrality_ = []; g.passModel(lp)
C = [] ; seen = set()
for i, (c, v) in enumerate(R):
    if len(c) >= ml and (v == 1).all() and B[c].all() and a["ru"][i] == 1 and a["rl"][i] < 1:
        k = c.tobytes()
        if k not in seen: seen.add(k); C.append((i, c))
t0 = time.time(); INF = highspy.kHighsInf; n = a["n"]; base = {}
def solve(fix, obj=True):
    """fix: {候補の番号: 値}"""
    for k in list(base):
        if k not in fix: (g.changeRowBounds(int(C[k][0]), float(a["rl"][C[k][0]]), 1.0) if mode == "r" else g.changeColBounds(int(k), 0.0, 1.0)); del base[k]
    for k, v in fix.items():
        if base.get(k) != v: (g.changeRowBounds(int(C[k][0]), float(v), float(v)) if mode == "r" else g.changeColBounds(int(k), float(v), float(v))); base[k] = v
    g.run(); s = g.modelStatusToString(g.getModelStatus())
    if s == "Infeasible": return INF, None
    return g.getInfo().objective_function_value, np.array(g.getSolution().col_value)
z, x = solve({}); print("候補の行", len(C), "LP", z, flush=True); Q = [(z, 0, {}, x)]; cnt = 0; nodes = lps = left = 0; lb = z; lbleft = INF; last = 0
while Q and time.time() - t0 < tl:
    z, _, fix, x = heapq.heappop(Q)
    if z >= cut - 1e-6: break
    lb = min(z, lbleft); nodes += 1
    if mode == "r": f = [(abs(x[c].sum() - 0.5), k) for k, (i, c) in enumerate(C) if k not in fix and 1e-5 < x[c].sum() < 1 - 1e-5]
    else: f = [(abs(x[j] - 0.5), j) for j in np.where(B & (x > 1e-5) & (x < 1 - 1e-5))[0]]
    f.sort(); f = f[:K]
    if not f: left += 1; lbleft = min(lbleft, z); continue
    best = None
    for _, k in f:
        r = [solve({**fix, k: v}) for v in (0, 1)]; lps += 2; d = [max(1e-6, min(q[0], cut) - z) for q in r]; s = d[0] * d[1]
        if best is None or s > best[0]: best = (s, k, r)
        if min(q[0] for q in r) >= cut - 1e-6: break
    for v in (0, 1):
        q = best[2][v]
        if q[0] < cut - 1e-6: cnt += 1; heapq.heappush(Q, (q[0], cnt, {**fix, best[1]: v}, q[1]))
    if time.time() - last > 15: last = time.time(); print(round(last - t0), "節", nodes, "LP", lps, "下界", round(lb, 4), "開", len(Q), "残り", left, flush=True)
print(p, mode, "K", K, "終わり:", "閉じた" if not Q or Q and Q[0][0] >= cut - 1e-6 else "時間切れ", "節", nodes, "LP", lps, "下界", min(cut, lbleft if not Q else min(Q[0][0], lbleft)), "行が整数の葉", left, "(その最小の下界", lbleft, ")", round(time.time() - t0, 1), "s")

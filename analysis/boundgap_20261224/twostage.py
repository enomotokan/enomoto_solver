"""「既定の所で先に解探し → 根を延ばす → もう一度解探し」の見込み (既存のログの重ね合わせ)。
g2 = min(既定の根の解探しの後の g, n の最後の g)。費用 = 既定の根の解探しの秒。n の走は費用のぶん短くなるので、n の最後の更新が 300 - 費用 より後なら「危うい」。
python3 twostage.py <ログの場所> <res,...>"""
import sys, io, contextlib
sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2]]
with contextlib.redirect_stdout(io.StringIO()): exec(open("incsrc.py").read())
W = {"n": [0, 0, 0], "2段": [0, 0, 0]}; risky = []; cost = []
sgn = lambda a, b: 0 if abs(a - b) <= max(1e-6, .01 * max(a, b)) else (0 if b == a else (1 if b < a else -1))
for (p, s), x in sorted(D.items()):
    if not {"tn_d", "tn_n"} <= set(x) or (solu.get(p) or {}).get("value") is None: continue
    v = float(solu[p]["value"]); o = [x[t].get("objective") for t in ("tn_d", "tn_n")]
    if None in o: continue
    R = [read(t, p, s, x[t]["objective"], v) for t in ("tn_d", "tn_n")]; g = [abs(float(k) - v) / max(1, abs(v)) for k in o]
    r = next((R[0][k][-1][1] for k in ("b", "a") if R[0][k]), 9e9); c = (R[0]["tree0"] or 0) - (R[0]["cut"] or 0) if R[0]["tree0"] else 0
    ext = (R[1]["cut"] or 0) - (R[0]["cut"] or 0); used = ext > 3; g2 = min(r, g[1]) if used else g[1]
    lastn = max([e[0] for k in "abt" for e in R[1][k]] or [0])
    W["n"][1 - sgn(g[0], g[1])] += 1; W["2段"][1 - sgn(g[0], g2)] += 1
    if used: cost.append(c)
    print(f"{p} 種{s}: 既定 {g[0]:.3g} / 既定の根だけ {r:.3g} / n {g[1]:.3g} / 2 段 {g2:.3g} | 延長 {ext:.0f} 秒・解探し 1 回目 {c:.0f} 秒・n の最後の更新 {lastn:.0f} 秒{' 危うい' if used and g2 < r and lastn > 300 - c else ''}")
cost.sort(); print("解 良・同・悪 (既定に対して):", W, "延長した対", len(cost), "1 回目の解探しの秒の中央", cost[len(cost)//2], "最大", cost[-1])

"""lp240.jsonl から、1T の交互 (二段解法から始め、使った秒が内点法の見込み k × (内点法の段の秒) に着いたら内点法 + クロスオーバーを始め、以後は遅れている側だけを進める) の秒を机上で出す。
秒を手間の代わりに使う粗い見積り。内点法の見込みは実測の内点法の秒 (前もって分かる理想) に、外れ e 倍を掛けて見る。python3 lp240_sim.py"""
import json, math, collections
from pathlib import Path
d = collections.defaultdict(dict)
for l in open(Path(__file__).with_name("lp240.jsonl")): r = json.loads(l); d[r["p"]][r["arm"]] = r
ok = lambda r: r["st"].lower() in ("optimal", "infeasible", "unbounded"); TL = 300.0
def ipm(r):
    e = {}; [e.setdefault(k, v) for k, v in r["ev"]]; return max(e.get("ipm_end", r["t"]) - e.get("xo_engine_start", 0), 1e-3), e.get("presolve_end", 0)
V = []
for p, v in d.items():
    if "def" in v and "xo" in v:
        f = lambda r: r["t"] if ok(r) else math.inf
        i, pre = ipm(v["xo"]); V.append((p, f(v["def"]), f(v["xo"]), i, pre))
def sim(a, b, i, pre, k):
    A, B, h = a - pre, b - pre, k * i  # 前処理は 1 回
    if A <= h: return min(a, TL)
    ta = 2 * A if A > h else A; tb = h + B if B <= h else 2 * B  # 内点法側が h に追いつくまでは内点法側だけが進む
    return min(TL, pre + min(ta, tb))
g = lambda f, Q, s: math.exp(sum(math.log((min(f(x), TL) + s) / (min(x[1], TL) + s)) for x in Q) / len(Q))
S = [("全部", V)] + [(n, [x for x in V if lo <= min(x[1], x[2]) < hi]) for n, lo, hi in (("<1", 0, 1), ("1-30", 1, 30), (">30", 30, 1e9))]
for n, Q in S:
    print(n, len(Q), "いつも xo %.3f %.3f" % tuple(g(lambda x: x[2], Q, s) for s in (1, 10)), " 理想 %.3f %.3f" % tuple(g(lambda x: min(x[1:3]), Q, s) for s in (1, 10)), " 交互 k:", *("%g: %.3f %.3f;" % (k, *(g(lambda x: sim(*x[1:], k), Q, s) for s in (1, 10))) for k in (0.25, 0.5, 1, 2, 4, 8)))
for k in (0.5, 1, 2, 4):
    w = sorted(((sim(*x[1:], k) + 1) / (min(x[1], TL) + 1), x[0], round(min(x[1], TL), 1), round(sim(*x[1:], k), 1)) for x in V); print("k", k, "解けた", sum(sim(*x[1:], k) < TL for x in V), "def", sum(x[1] < TL for x in V), "遅い", [(round(r, 2), *y) for r, *y in w[::-1][:10]])
print("\n一度だけ乗り換える形 (着いたら内点法 + クロスオーバーを最後まで):")
one = lambda a, b, i, pre, k: min(a, TL) if a - pre <= k * i else min(TL, k * i + b)
for k in (0.5, 1, 2, 4):
    print(k, *("%s %.3f %.3f;" % (n, *(g(lambda x: one(*x[1:], k), Q, s) for s in (1, 10))) for n, Q in S), "解けた", sum(one(*x[1:], k) < TL for x in V), "遅い", sorted(((round((one(*x[1:], k) + 1) / (min(x[1], TL) + 1), 1), x[0]) for x in V), reverse=True)[:5])
it = [dict(v["xo"]["ev"]).get("xo_ipm_iters") for p, v in d.items() if "xo" in v and "ev" in v["xo"]]; it = sorted(x for x in it if x); print("内点法の反復: 数", len(it), "平均 %.1f 中央 %g 四分位 %g %g" % (sum(it) / len(it), it[len(it) // 2], it[len(it) // 4], it[3 * len(it) // 4]))
print("\n倍々 (着いたら内点法側を相手の r 倍まで、次に二段解法を内点法側の r 倍まで…) と、内点法側に w 倍の手間を許す等分:")
def dbl(a, b, i, pre, k, r):
    A, B = a - pre, b - pre; ua, ub = min(A, k * i), 0.0
    if A <= k * i: return min(a, TL)
    while True:
        ub = r * ua
        if B <= ub: return min(TL, pre + ua + B)
        ua = r * ub
        if A <= ua: return min(TL, pre + ub + A)
        if ua + ub > TL: return TL
def wt(a, b, i, pre, k, w):
    A, B, h = a - pre, b - pre, k * i
    if A <= h: return min(a, TL)
    return min(TL, pre + min(A + w * A, B + max(h, B / w)))
for nm, F, X in (("倍々 r", dbl, (1.001, 1.5, 2, 4)), ("w", wt, (1, 2, 4))):
    for x0 in X:
        for k in (0.5, 1): f = lambda x: F(*x[1:], k, x0); print(nm, x0, "k", k, *("%s %.3f %.3f;" % (n, *(g(f, Q, s) for s in (1, 10))) for n, Q in S), "解けた", sum(f(x) < TL for x in V), "遅い", sorted(((round((f(x) + 1) / (min(x[1], TL) + 1), 1), x[0]) for x in V), reverse=True)[:3])

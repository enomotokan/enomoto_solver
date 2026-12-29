"""30 秒超の損を「残りが短い見込みなら移らない」で減らせる余地の見積もり (机上だけ): python3 lp240_stay.py <.def の置き場> <.xo の置き場>
二段解法の手間が (用意 + 48 回分) に着いた所で、二段解法の残りの手間を「真の残り × 外れ」で見積もり、内点法 1 回の見込みより短ければ、その見積もりの分だけ続けてから (着いてもまだ終わらなければ) 交互に入る。
外れは対数正規 (σ は log2 の単位)。σ=0 は残りが完全に分かる理想"""
import io, contextlib, random, sys
from pathlib import Path
with contextlib.redirect_stdout(io.StringIO()): exec(open(Path(__file__).with_name("lp240_xratio.py")).read())
def parts(p):
    a, x = A[p], X[p]; full = min((D.get(p) or D0[p])["t"] or TL, TL); opt = a["st"] == "optimal"
    wa = a["w"] if opt else (math.inf if full >= TL else a["w"] * max(full, a["sec"]) / max(a["sec"], 1e-9))
    return a, x, full, wa, a["sec"] / max(a["w"], 1e-9) * (full / a["sec"] if opt and a["sec"] > 0.05 else 1), x["setup"] + x["loop"] + x["rest"]
def stay(p, k, sg, rnd, back=1.0):
    a, x, full, wa, sa, wx = parts(p); sx = x["sec"] / max(wx, 1e-9); one = x["setup"] + k * 33 * x["one"]
    if wa <= one: return full
    ua = one; rem = (wa - one) * 2 ** rnd.gauss(0, sg) if wa < math.inf else math.inf
    if rem < back * one: ua = one + min(rem * 1.0, back * one)
    if wa <= ua: return full
    ux = 0.0
    while True:
        ux = max(ux, 2 * ua)
        if wx <= ux: return min(TL, ua * sa + wx * sx)
        ua = 2 * ux
        if wa <= ua: return min(TL, full + ux * sx)
F = lambda p: min((D.get(p) or D0[p])["t"] or TL, TL); best = lambda p: min(F(p), X[p]["sec"])
bands = (("全部", 0, 1e9), ("1〜30 秒", 1, 30), ("30 秒超", 30, 1e9)); k = 48 / 33
for n, lo, hi in bands:
    Q = [p for p in P if lo <= best(p) < hi]; row = []
    for sg in (None, 0, 1, 2):
        v = [g(lambda p: (sim(p, k) if sg is None else stay(p, k, sg, rnd)), Q, 1) for s in range(1 if sg in (None, 0) else 40) for rnd in [random.Random(s)]]
        row.append(("今の交互" if sg is None else f"σ={sg}", round(sum(v) / len(v), 3)))
    print(n, len(Q), row, "理想", round(g(best, Q, 1), 3))
print("30 秒超の内訳 (既定・内点法・交互・残りが分かる形):", [(p, round(F(p)), round(X[p]["sec"]), round(sim(p, k)), round(stay(p, k, 0, random))) for p in P if best(p) >= 30])
los = [p for p in P if F(p) >= 1 and sim(p, k) > F(p) * 1.1 + 0.3]; hit = [p for p in los if (lambda t: t[3] - (t[1]["setup"] + k * 33 * t[1]["one"]) < t[1]["setup"] + k * 33 * t[1]["one"])(parts(p))]
print("交互で遅くなる問題", len(los), "うち、着いた時の残りが内点法 1 回分より短い", len(hit), "損の秒", round(sum(sim(p, k) - F(p) for p in los)), "→ 減らせる", round(sum(sim(p, k) - F(p) for p in hit)))
# 30 秒超は手間の記録 (60 秒まで) に載らない問題が多いので、実測の 126 問で粗く見る: 既定の秒が内点法 (明示) の秒の 2 倍より短い = 内点法 1 回分に着いた時の残りが内点法 1 回分より短い、とみなし、
# そこで移らなければ既定の秒で終わるとする。外れ σ は同じく log2 の対数正規で、間違えて移らなかった問題は内点法 1 回分だけ遅れる
Z = {}
for r in map(json.loads, open(Path(__file__).with_name("lp240_alt3.jsonl"))): Z.setdefault(r["p"], {})[r["arm"]] = min(r["t"] or TL, TL)
Z = {p: (v["def"], v["alb66"], min(xo[p]["t"] or TL, TL)) for p, v in Z.items() if len(v) == 3 and p in xo}
def meas(v, sg, rnd):
    d, a, x = v
    rem = max(d - x, 0) if d > x else 0
    if rem * 2 ** rnd.gauss(0, sg) < x: return min(TL, d if rem < x else a + x)
    return a
for n, lo, hi in bands:
    Q = [v for v in Z.values() if lo <= min(v[0], v[2]) < hi]; h = lambda f, s: math.exp(sum(math.log((f(v) + s) / (v[0] + s)) for v in Q) / len(Q))
    print("実測", n, len(Q), "今の交互 %.3f/%.3f" % (h(lambda v: v[1], 1), h(lambda v: v[1], 10)), *("σ=%g %.3f/%.3f" % (sg, *(np.mean([h(lambda v: meas(v, sg, rnd), s) for i in range(1 if sg == 0 else 40) for rnd in [random.Random(i)]]) for s in (1, 10))) for sg in (0, 1, 2)))
# 上の実測の式は、内点法の秒 x が前もって正しく分かる (既定 ≤ x なら移らない) ことも含むので甘い。その分だけ (門 = 本当の x) を分けて出す
for n, lo, hi in bands:
    Q = [v for v in Z.values() if lo <= min(v[0], v[2]) < hi]; h = lambda f, s: math.exp(sum(math.log((f(v) + s) / (v[0] + s)) for v in Q) / len(Q))
    f1 = lambda v: v[0] if v[0] <= v[2] else v[1]
    f2 = lambda v: v[0] if v[2] < v[0] < 2 * v[2] else v[1]
    print("内訳", n, "門が正しいだけ %.3f" % h(f1, 1), "残りの見積もりだけ %.3f" % h(f2, 1), "数", sum(v[0] <= v[2] for v in Q), sum(v[2] < v[0] < 2 * v[2] for v in Q), len(Q))

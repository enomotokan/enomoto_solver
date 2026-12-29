"""3.8 の表: python bench9sum.py → 9 問の組ごとの秒・下界の差 (最適値 − 下界) と、線の判定の数"""
import json, math, collections
O = {"glass4": 1200012600, "graphdraw-domain": 19686, "ic97_potential": 3942, "icir97_tension": 6375, "neos-4338804-snowy": 1471, "neos-5107597-kakapo": 3645, "rocII-5-11": -6.675504731538, "supportcase26": 1745.123813, "neos-1456979": 176}
T = collections.defaultdict(dict)
for r in map(json.loads, open("bench9.jsonl")): T[r["p"]].setdefault(r["cond"], {})[r["arm"]] = r
ok = lambda r: r["status"] == "optimal"; gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else None
print("| 問題 | 組 | 元 | `s` | 秒の比 | 下界の差の比 |\n|---|---|---|---|---|---|"); both, cap, n = [], [], [0, 0]
f = lambda p, r: f"{r['time']:.0f} 秒" if ok(r) else f"切れ (解 {r['objective']:.7g}、下界 {r['bound']:.7g})"
S = []
for p, C in T.items():
    q, g = [], []
    for c, v in C.items():
        a, b = v["0"], v["s"]; n[0] += ok(a); n[1] += ok(b); x = y = None
        if ok(a) or ok(b): x = (b["time"] if ok(b) else 300) / (a["time"] if ok(a) else 300); q.append(x); cap.append(x)
        if ok(a) and ok(b): both.append(x)
        if not ok(a) and not ok(b): y = (O[p] - b["bound"]) / (O[p] - a["bound"]); g.append(y)
        print(f"| {p} | {c} | {f(p, a)} | {f(p, b)} | {'' if x is None else f'{x:.2f}'} | {'' if y is None else f'{y:.2f}'} |")
    S.append((p, len(C), q and round(gm(q), 2), g and round(gm(g), 2)))
print(); [print(*s) for s in S]; print("解けた数 元・s", n, "両方解けた組の比", gm(both), len(both), "どちらか解けた組 (切れは 300 秒)", gm(cap), len(cap))

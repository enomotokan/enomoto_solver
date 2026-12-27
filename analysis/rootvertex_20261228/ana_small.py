"""README 4 節の決めどおりの集計"""
import json, math, random
P = json.load(open("problems.json"))["sens"][1:9]; R = {(r["p"], r["seed"], r["k"]): r for r in map(json.loads, open("res_small.jsonl")) if r["p"] in P}
mean = lambda v: sum(v) / len(v); var = lambda v: sum((a - mean(v)) ** 2 for a in v) / (len(v) - 1)
Y = {"節点数": lambda r: math.log(r["nodes"] + 10), "秒": lambda r: math.log((r["time"] if r["status"] == "optimal" else 60) + 10)}
def ci(d, q, n=4000):
    k = sorted(d); rng = random.Random(1); z = sorted(mean([d[a] for a in rng.choices(k, k=len(k))]) for _ in range(n)); return mean([d[a] for a in k]), z[int(n * (1 - q) / 2)], z[int(n * (1 + q) / 2) - 1]
g = lambda *k: R.get(k); f = lambda r: "-" if r is None else f"{r['nodes']}{'' if r['status'] == 'optimal' else '*'} ({r['time']:.0f})"
print("落ち:", [k for k, r in R.items() if r["status"] not in ("optimal", "time_limit")]); print("木に入らなかった:", [k for k, r in R.items() if not r["rv"]]); print("元に戻した:", [k for k, r in R.items() if any(v["res"] == "restored" for v in r["rv"])])
o = {}; [o.setdefault(r["p"], []).append(r["obj"]) for r in R.values() if r["status"] == "optimal"]; print("目的値の食い違い:", {k: (min(v), max(v)) for k, v in o.items() if max(v) - min(v) > 1.1e-4 * max(1, abs(max(v)))})
b = [(p, s, k) for (p, s, k), r in R.items() if r["rv"] and g(p, s, "t0") and g(p, s, "t0")["rv"] and any(abs(r["rv"][0]["before"][q] - g(p, s, "t0")["rv"][0]["before"][q]) > 1e-6 for q in ("nfrac", "fsum", "tight"))]; print("木の直前までの道筋が t0 と違う走:", b)
print("\n節点数 (秒)、* は時間切れ\n\n| 問題 | 種 | t0 | t99 | t1 | t2 | t3 | t4 | t5 |\n|---|---|---|---|---|---|---|---|---|")
for p in P:
    for s in (1, 2): print(f"| {p} | {s} | " + " | ".join(f(g(p, s, k)) for k in ("t0", "t99", "t1", "t2", "t3", "t4", "t5")) + " |")
    print(f"| {p} | 3・4・5 | " + "、".join(f(g(p, s, "t0")) for s in (3, 4, 5)) + " | | | | | | |")
for name, y in Y.items():
    print(f"\n### 散らばり: {name} (対数の標準偏差)\n\n| 問題 | 頂点の間 | 種の間 | 置き直しだけ |\n|---|---|---|---|"); L, Z = {}, {}
    for p in P:
        v = mean([var([y(g(p, s, k)) for k in ("t0", "t1", "t2", "t3", "t4", "t5")]) for s in (1, 2)]); w = var([y(g(p, s, "t0")) for s in range(1, 6)]); z = mean([(y(g(p, s, "t99")) - y(g(p, s, "t0"))) ** 2 / 2 for s in (1, 2)])
        print(f"| {p} | {math.sqrt(v):.3f} | {math.sqrt(w):.3f} | {math.sqrt(z):.3f} |"); e = 1e-4; L[p] = math.log((v + e) / (w + e)); Z[p] = math.log((v + e) / (z + e))
    print("\nlog(頂点の間の分散 ÷ 種の間) の平均 [95%%]: %+.2f [%+.2f, %+.2f]" % ci(L, .95)); print("log(頂点の間の分散 ÷ 置き直しだけ) の平均 [95%%] (参考): %+.2f [%+.2f, %+.2f]" % ci(Z, .95))
def rk(v): return [sum(a < b for a in v) + (sum(a == b for a in v) - 1) / 2 for b in v]
def sp(a, b):
    a, b = rk(a), rk(b); m = mean(a); x = sum((i - m) ** 2 for i in a); z = sum((i - m) ** 2 for i in b); return sum((i - m) * (j - m) for i, j in zip(a, b)) / math.sqrt(x * z) if x > 0 and z > 0 else None
print("\n### 順位相関 (正 = 決めた向きどおり) [98.75%]\n\n| 量 | 節点数 | 秒 | 1 つ選んだときの節点数 ÷ t0 [95%] | 使えた問題 |\n|---|---|---|---|---|")
for n, (q, sg) in {"小数の列の数": ("nfrac", -1), "小数の度合いの和": ("fsum", -1), "固定できる列の数": ("rcfix", 1), "締まった行の数": ("tight", -1)}.items():
    D = {"節点数": {}, "秒": {}}; G = {}
    for p in P:
        for s in (1, 2):
            r = [g(p, s, k) for k in ("t0", "t1", "t2", "t3", "t4", "t5")]
            if any(not t["rv"] or t["rv"][0]["after"][q] is None for t in r): continue
            v = [sg * t["rv"][0]["after"][q] for t in r]
            for m, y in Y.items():
                c = sp(v, [-(y(t) + (100 if t["status"] != "optimal" else 0)) for t in r])
                if c is not None: D[m].setdefault(p, []).append(c)
            G.setdefault(p, []).append(Y["節点数"](r[v.index(max(v))]) - Y["節点数"](r[0]))
    h = lambda d, q: "%+.3f [%+.3f, %+.3f]" % ci({p: mean(v) for p, v in d.items()}, q) if len(d) > 2 else "-"
    print(f"| {n} | {h(D['節点数'], .9875)} | {h(D['秒'], .9875)} | " + ("%.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in ci({p: mean(v) for p, v in G.items()}, .95)) if len(G) > 2 else "-") + f" | {len(D['節点数'])} |")
M = {p: mean([mean([Y["節点数"](g(p, s, f"t{k}")) for k in range(1, 6)]) - Y["節点数"](g(p, s, "t0")) for s in (1, 2)]) for p in P}; print("\n選ばずに頂点を変えたときの節点数 ÷ t0 [95%%]: %.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in ci(M, .95)))
v = [r["rv"][0] for (p, s, k), r in R.items() if r["rv"] and k not in ("t0", "t99")]; print("頂点を作る手間: 反復の中央値", sorted(a["iters"] for a in v)[len(v) // 2], "秒の中央値", sorted(a["secs"] for a in v)[len(v) // 2], "最大", max(a["secs"] for a in v), "、整数列の値が動かない頂点", sum(a["dx"] == 0 for a in v), "/", len(v))

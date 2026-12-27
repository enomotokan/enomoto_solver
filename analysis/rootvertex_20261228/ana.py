"""README 3 節の決めどおりの集計: python3 ana.py"""
import json, math, os, random
P = json.load(open("problems.json")); L = lambda f: [json.loads(l) for l in open(f)] if os.path.exists(f) else []
sel, hold, cut = L("res_sel.jsonl"), L("res_hold.jsonl"), L("res_cut.jsonl"); R = {(r["p"], r["seed"], r["k"]): r for r in sel + hold + cut}
y = lambda r: math.log(r["nodes"] + 10) if r["status"] == "optimal" else math.log(r["nodes"] + 10) + 100  # 時間切れは最も悪い側 (順位だけに使う)
yl = lambda r: math.log(r["nodes"] + 10); mean = lambda v: sum(v) / len(v)
sd = lambda v: math.sqrt(sum((a - mean(v)) ** 2 for a in v) / (len(v) - 1)) if len(v) > 1 else float("nan")
def ci(d, q, n=4000):
    k = sorted(d); rng = random.Random(1); z = sorted(mean([d[a] for a in rng.choices(k, k=len(k))]) for _ in range(n)); return mean([d[a] for a in k]), z[int(n * (1 - q) / 2)], z[int(n * (1 + q) / 2) - 1]
bad = [(r["p"], r["seed"], r["k"], r["status"]) for r in R.values() if r["status"] not in ("optimal", "time_limit")]; print("落ち:", bad)
o = {}; [o.setdefault(r["p"], set()).add(round(r["obj"], 4)) for r in R.values() if r["status"] == "optimal"]; print("目的値の食い違い:", {k: v for k, v in o.items() if max(v) - min(v) > 1e-3 * max(1, abs(max(v)))})
print("木に入らなかった (ROOTVERT なし):", [(r["p"], r["seed"], r["k"]) for r in R.values() if not r["rv"]]); print("元に戻した:", [(r["p"], r["seed"], r["k"]) for r in R.values() if any(v["res"] == "restored" for v in r["rv"])])
NT = {p for p in P["sens"] + P["ctrl"] if any(r["p"] == p for r in R.values()) and not any(r["rv"] for r in R.values() if r["p"] == p)}; print("木に入らないので散らばりから外す問題:", NT)
for g in ("sens", "ctrl"): P[g] = [p for p in P[g] if p not in NT]
print("\n## 節点数 (* は時間切れ)\n\n| 問題 | 種 | t0 | t99 | 頂点 |\n|---|---|---|---|---|")
f = lambda r: "-" if r is None else str(r["nodes"]) + ("" if r["status"] == "optimal" else "*")
VK = {1: range(1, 6), 2: range(1, 6), 3: range(6, 11)}
for p in P["sens"] + P["ctrl"]:
    for s in (1, 2, 3): print(f"| {p} | {s} | {f(R.get((p, s, 't0')))} | {f(R.get((p, s, 't99')))} | " + "・".join(f(R.get((p, s, f"t{k}"))) for k in VK[s]) + " |")
print("\n## 散らばり (対数の標準偏差、問題の平均)\n\n| 組 | 頂点の間 (同じ種) | 種の間 (t0) | 2 走の差から: t99 と t0 | t の 1 本と t0 |\n|---|---|---|---|---|")
for g in ("sens", "ctrl"):
    a, b, c, d = {}, {}, {}, {}
    for p in P[g]:
        w = [sd([yl(R[p, s, f"t{k}"]) for k in VK[s] if (p, s, f"t{k}") in R]) for s in (1, 2, 3)]; w = [v for v in w if v == v]
        if w: a[p] = math.sqrt(mean([v * v for v in w]))
        t = [yl(R[p, s, "t0"]) for s in (1, 2, 3) if (p, s, "t0") in R]
        if len(t) > 1: b[p] = sd(t)
        e = [(yl(R[p, s, "t99"]) - yl(R[p, s, "t0"])) ** 2 / 2 for s in (1, 2, 3) if (p, s, "t99") in R and (p, s, "t0") in R]
        if e: c[p] = math.sqrt(mean(e))
        e = [(yl(R[p, s, f"t{k}"]) - yl(R[p, s, "t0"])) ** 2 / 2 for s in (1, 2, 3) for k in VK[s] if (p, s, f"t{k}") in R and (p, s, "t0") in R]
        if e: d[p] = math.sqrt(mean(e))
    print(f"| {g} | " + " | ".join("%.3f [%.3f, %.3f]" % ci(x, .95) if x else "-" for x in (a, b, c, d)) + " |")
Q = {"小数の列の数": ("nfrac", -1), "小数の度合いの和": ("fsum", -1), "固定できる列の数": ("rcfix", 1), "締まった行の数": ("tight", -1)}
def rk(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for t in range(i, j + 1): r[o[t]] = (i + j) / 2
        i = j + 1
    return r
def spear(a, b):
    a, b = rk(a), rk(b); ma, mb = mean(a), mean(b); sa = sum((x - ma) ** 2 for x in a); sb = sum((x - mb) ** 2 for x in b)
    return sum((x - ma) * (z - mb) for x, z in zip(a, b)) / math.sqrt(sa * sb) if sa > 0 and sb > 0 else None
print("\n## 順位相関 (正 = 決めた向きどおり、良い量の頂点の節点が少ない)\n\n| 量 | 選ぶ側 (種 1・2、t0〜t5) [98.75%] | 問題数 | 確かめる側 (種 3、t0・t6〜t10) [95%] | 問題数 |\n|---|---|---|---|---|"); C = {}
for name, (key, sg) in Q.items():
    row = []
    for seeds, q in (((1, 2), .9875), ((3,), .95)):
        d = {}
        for p in P["sens"] + P["ctrl"]:
            for s in seeds:
                g = [R[p, s, k] for k in ["t0"] + [f"t{k}" for k in VK[s]] if (p, s, k) in R and R[p, s, k]["rv"]]
                v = [r["rv"][0]["after"][key] for r in g]
                if len(g) < 4 or None in v: continue
                c = spear([sg * a for a in v], [-y(r) for r in g])
                if c is not None: d.setdefault(p, []).append(c)
        d = {p: mean(v) for p, v in d.items()}; row += ["%+.3f [%+.3f, %+.3f]" % ci(d, q) if len(d) > 2 else "-", len(d)]
    print(f"| {name} | " + " | ".join(map(str, row)) + " |")
print("\n## その量で 1 つ選んだときの節点数 (+10) の比 ÷ t0 (同点は番号の小さい方、時間切れはその数のまま)\n\n| 選び方 | 選ぶ側 [95%] | 確かめる側 [95%] |\n|---|---|---|")
def pick(fn, seeds):
    d = {}
    for p in P["sens"] + P["ctrl"]:
        for s in seeds:
            g = [R[p, s, k] for k in ["t0"] + [f"t{k}" for k in VK[s]] if (p, s, k) in R and R[p, s, k]["rv"]]
            if len(g) >= 4 and g[0]["k"] == "t0" and (v := fn(g)) is not None: d.setdefault(p, []).append(v - yl(g[0]))
    d = {p: mean(v) for p, v in d.items()}; return "%.3f [%.3f, %.3f] (%d)" % (*(math.exp(a) for a in ci(d, .95)), len(d)) if len(d) > 2 else "-"
for name, (key, sg) in Q.items():
    fn = lambda g: None if any(r["rv"][0]["after"][key] is None for r in g) else yl(max(g, key=lambda r: sg * r["rv"][0]["after"][key])); print(f"| {name} | {pick(fn, (1, 2))} | {pick(fn, (3,))} |")
print(f"| 頂点の平均 (選ばない) | {pick(lambda g: mean([yl(r) for r in g[1:]]), (1, 2))} | {pick(lambda g: mean([yl(r) for r in g[1:]]), (3,))} |")
print(f"| 後から見た最良 (参考、t0 を含む 6 つの最小) | {pick(lambda g: min(map(yl, g)), (1, 2))} | {pick(lambda g: min(map(yl, g)), (3,))} |")
v = [r["rv"][0] for r in R.values() if r["rv"] and r["k"][0] == "t" and r["k"] not in ("t0", "t99")]
if v: h = sorted(a["secs"] for a in v); print(f"\n頂点 1 つを作る手間: 反復の中央値 {sorted(a['iters'] for a in v)[len(v) // 2]}、秒の中央値 {h[len(h) // 2]:.4f}・最大 {h[-1]:.3f}。値の動いた整数列 0 の頂点 {sum(a['dx'] == 0 for a in v)} / {len(v)}")
if cut:
    print("\n## カットの前で変えた場合 (種 1)\n\n| 問題 | 既定 | c1〜c5 | 対数の標準偏差 c / t |\n|---|---|---|---|")
    for p in P["sens"][:5]:
        c = [R[p, 1, f"c{k}"] for k in range(1, 6) if (p, 1, f"c{k}") in R]; t = [R[p, 1, f"t{k}"] for k in range(1, 6) if (p, 1, f"t{k}") in R]
        print(f"| {p} | {f(R.get((p, 1, 't0')))} | " + "・".join(map(f, c)) + f" | {sd([yl(r) for r in c]):.2f} / {sd([yl(r) for r in t]):.2f} |")

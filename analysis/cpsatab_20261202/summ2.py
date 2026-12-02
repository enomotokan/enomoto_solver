"""2 節の集計: python summ2.py [res1.jsonl] [res2.jsonl] → 設定ごとに、既定 (res1 の 4 ワーカーの行) と比べた最後の gap・最初の解の時刻・primal integral。
- 参照値: その問題の全ての回 (res1・res2) で最も良い目的値。向き (最小化か最大化か) は bound と目的値の大小、無ければ改善の列の向きで決める。
- gap(z) = |z − 参照値| / max(|z|, |参照値|, 1)。解が無い間は 1。
- primal integral: 0〜60 秒で gap を時間で積分し 60 で割る (0〜1、小さいほど良い)。
- 種 1〜3 の算術平均を問題ごとに出し、設定ごとに既定との比 (幾何平均、+0.01 を足して 0 を避ける) を全問で出す。"""
import json, sys, math, collections
f1 = sys.argv[1] if len(sys.argv) > 1 else "res1.jsonl"
f2 = sys.argv[2] if len(sys.argv) > 2 else "res2.jsonl"
rows = [json.loads(l) for l in open(f1) if json.loads(l)["workers"] == 4]
for r in rows: r["tag"] = "base"
rows += [json.loads(l) for l in open(f2)]
probs = sorted({r["problem"] for r in rows if r["tag"] != "base"})
tags = ["base"] + sorted({r["tag"] for r in rows} - {"base"}, key=["nolns", "nocst", "novar", "nofjls", "lin0", "lin2", "nocore", "nonolp"].index)
def sense(rr):
    for r in rr:
        o, b = r["result"].get("objective"), r["result"].get("bound")
        if r["inc"] and o is not None and b is not None and o != b: return 1 if b < o else -1
    for r in rr:
        if len(r["inc"]) > 1 and r["inc"][0][1] != r["inc"][-1][1]: return 1 if r["inc"][-1][1] < r["inc"][0][1] else -1
    return 1
M = {}
for p in probs:
    rr = [r for r in rows if r["problem"] == p]
    s = sense(rr)
    vals = [s * r["inc"][-1][1] for r in rr if r["inc"]]
    if not vals: continue
    ref = s * min(vals)
    g = lambda z: abs(z - ref) / max(abs(z), abs(ref), 1)
    for r in rr:
        inc, tl = r["inc"], r["tl"]
        if not inc: M[(p, r["tag"], r["seed"])] = (1.0, None, 1.0); continue
        pi, t0, g0 = 0.0, 0.0, 1.0
        for t, z, _ in inc:
            t = min(t, tl); pi += g0 * (t - t0); t0, g0 = t, g(z)
        pi += g0 * (tl - t0)
        M[(p, r["tag"], r["seed"])] = (g(inc[-1][1]), inc[0][0], pi / tl)
def avg(p, t, k):
    v = [M[(p, t, s)][k] for s in (1, 2, 3) if (p, t, s) in M]
    if not v or any(x is None for x in v): return None if not v else (math.inf if k == 1 else None)
    return sum(v) / len(v)
names = {0: "最後の gap", 1: "最初の解の時刻 (秒)", 2: "primal integral"}
for k in (0, 1, 2):
    print(f"== {names[k]} (種 1〜3 の平均)")
    print("| 問題 | " + " | ".join(tags) + " |")
    print("|---|" + "---:|" * len(tags))
    for p in probs:
        cells = []
        for t in tags:
            v = avg(p, t, k)
            cells.append("-" if v is None else ("無" if v == math.inf else (f"{v:.2f}" if k == 1 else f"{v:.4f}")))
        print(f"| {p} | " + " | ".join(cells) + " |")
    cells = []
    for t in tags[1:]:
        lr, n = 0.0, 0
        for p in probs:
            a, b = avg(p, "base", k), avg(p, t, k)
            if a is None or b is None or math.inf in (a, b): continue
            lr += math.log((b + 0.01) / (a + 0.01)); n += 1
        cells.append(f"{math.exp(lr / n):.2f} ({n} 問)" if n else "-")
    print("| **既定との比 (幾何平均)** | 1 | " + " | ".join(cells) + " |")
    print()

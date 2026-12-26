"""段ごとの正味の秒が csd → csdl で一貫して動いたか (枠のずれを探す)。python3 frame_ts.py 結果.jsonl [札]
組ごとに 秒の割合の log 比 (両腕とも 0.3 秒以上かどちらかが 1 秒以上の段だけ、+0.05 秒でならす) を取り、増えた数・減った数・相乗平均・符号の検定の p を出す。"""
import json, sys, math
TAG = sys.argv[2] if len(sys.argv) > 2 else "t1x300"
R = {}
for r in map(json.loads, open(sys.argv[1])):
    if r["tag"].endswith(TAG) and r.get("tk"): R.setdefault((r["problem"], r["seed"]), {})[r["tag"].split("_")[0]] = r
def f(r):
    o = {}
    for k, v in r["tk"].items():
        if not isinstance(v, list): continue
        if k.startswith("s:"): k = "s:全部"
        elif k.startswith("dive"): k = "dive"
        elif k.startswith("ipm"): k = "ipm"
        elif k.startswith("b:"): k = "b:全部"
        o[k] = o.get(k, 0) + v[1]
    return o
T = {}
for k, v in R.items():
    if len(v) < 2: continue
    a, b = f(v["def"]), f(v["csdl"]); A, B = sum(a.values()), sum(b.values())
    for s in set(a) | set(b):
        x, y = a.get(s, 0), b.get(s, 0)
        if max(x, y) >= 1 or min(x, y) >= .3: T.setdefault(s, []).append((math.log((y + .05) / B / ((x + .05) / A)), k))
def p(u, d):
    n = u + d; m = min(u, d); return min(1, 2 * sum(math.comb(n, i) for i in range(m + 1)) / 2 ** n)
print("| 段 | 組 | 増 | 減 | 割合の比 | 符号の検定 p | 大きく増えた組 | 大きく減った組 |\n|---|---|---|---|---|---|---|---|")
for s, l in sorted(T.items(), key=lambda x: -len(x[1])):
    if len(l) < 6: continue
    l.sort(); u = sum(x > .02 for x, _ in l); d = sum(x < -.02 for x, _ in l)
    g = lambda q: "、".join(f"{k[0]}/{k[1]} {math.exp(x):.2f}" for x, k in q)
    print(f"| {s} | {len(l)} | {u} | {d} | {math.exp(sum(x for x,_ in l)/len(l)):.2f} | {p(u,d):.3f} | {g(l[::-1][:3])} | {g(l[:3])} |")

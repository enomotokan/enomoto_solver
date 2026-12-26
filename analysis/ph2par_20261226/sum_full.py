"""最後までの走 (res_full.jsonl) の集計。python3 sum_full.py
閉 = (終わりの下界 − 根の LP) ÷ (両腕・全部の種での最良の解 − 根の LP) の %。差は 0.3 − 既定。ギャップ = |解 − 下界| ÷ |解| の %。"""
import json, math, collections
R = [json.loads(l) for l in open("res_full.jsonl")]
d = collections.defaultdict(dict)
for r in R: d[r["problem"], r["seed"]][r["tag"]] = r["result"]
m = lambda v: sum(v) / len(v)
P = sorted({k[0] for k in d}); A = ("def", "h3"); T = collections.defaultdict(list); rat = []
print("| 問題 | 解けた 既定/0.3 | 秒 (種 1/2/3) 既定 → 0.3 | 閉 % 既定 → 0.3 | 閉の差 (種 1/2/3) | 解の平均 既定 → 0.3 | ギャップ % 既定 → 0.3 | ノード (幾何) 既定 → 0.3 |\n|---|---|---|---|---|---|---|---|")
for p in P:
    V = [d[p, s] for s in (1, 2, 3)]; best = min(v[a]["objective"] for v in V for a in A)
    C = {a: [100 * (v[a]["bound"] - v[a]["root_lp_value"]) / (best - v[a]["root_lp_value"]) for v in V] for a in A}
    G = {a: [100 * abs(v[a]["objective"] - v[a]["bound"]) / abs(v[a]["objective"]) for v in V] for a in A}
    N = {a: math.exp(m([math.log(v[a]["nodes"] + 1) for v in V])) - 1 for a in A}
    S = {a: sum(v[a]["status"] == "optimal" for v in V) for a in A}
    O = {a: m([v[a]["objective"] for v in V]) for a in A}
    for a in A: T[a, "s"].append(S[a]); T[a, "c"].append(m(C[a])); T[a, "g"].append(m(G[a])); T[a, "o"].append(100 * (O[a] - best) / abs(best))
    if S["def"] == S["h3"] == 3: rat += [(v["h3"]["time"] + 1) / (v["def"]["time"] + 1) for v in V]
    tm = lambda a: "300" if S[a] == 0 else " / ".join(f"{v[a]['time']:.1f}" for v in V)
    print(f"| {p} | {S['def']}/{S['h3']} | {tm('def')} → {tm('h3')} | {m(C['def']):.1f} → {m(C['h3']):.1f} | {' / '.join(f'{y-x:+.1f}' for x, y in zip(C['def'], C['h3']))} | {O['def']:.6g} → {O['h3']:.6g} | {m(G['def']):.1f} → {m(G['h3']):.1f} | {N['def']:.0f} → {N['h3']:.0f} |")
    z = [v[a]["objective"] for v in V for a in A if v[a]["status"] == "optimal"]
    b = max(v[a]["bound"] for v in V for a in A)
    if (z and max(z) - min(z) > 1e-6 * max(1, abs(z[0]))) or b > best + 1e-5 * max(1, abs(best)): print("食い違い", p, z, b, best)
print()
for a in A: print(a, "解けた", sum(T[a, "s"]), f"閉の平均 {m(T[a,'c']):.1f}% ギャップの平均 {m(T[a,'g']):.1f}% 解の差の平均 {m(T[a,'o']):.2f}%")
no = [i for i, p in enumerate(P) if not p.startswith("nexp")]
for a in A: print(a, "nexp を除く", f"閉 {m([T[a,'c'][i] for i in no]):.1f}% ギャップ {m([T[a,'g'][i] for i in no]):.1f}% 解の差 {m([T[a,'o'][i] for i in no]):.2f}%")
print(f"両腕とも解けた {len(rat)} 組の秒の比 (0.3 ÷ 既定、+1 秒の幾何) {math.exp(m([math.log(x) for x in rat])):.3f}")

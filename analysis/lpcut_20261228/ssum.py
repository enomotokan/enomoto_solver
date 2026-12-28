"""(2) の表: python ssum.py <結果.jsonl>。比は (秒 + 1)、時間切れは 120 秒。解けない組は残りのギャップの比も出す"""
import json, math, sys
from root import S
R = {}
for r in map(json.loads, open(sys.argv[1])):
    R.setdefault((r["p"], r["q"], r["s"]), {})[r["arm"]] = r
arms = sorted({a for v in R.values() for a in v} - {"0"}, reverse=True)
L, G, B = {a: {} for a in arms}, {a: {} for a in arms}, []
print("| 問題 | 組 | 切 | " + " | ".join(arms) + " |\n|---|---|---|" + "---|" * len(arms))
for (p, q, s), v in sorted(R.items()):
    f = lambda r: f"{r['time']:.1f} ({r['nodes']})" if r["status"] == "optimal" else f"切れ {r['bound']:.6g}/{r['objective'] if r['objective'] is not None else '–'}" if r["bound"] is not None else r["status"]
    for a, r in v.items():
        if r["status"] == "optimal" and abs(r["objective"] - S[p]) > 1e-4 * max(1, abs(S[p])):
            B.append((p, q, s, a, r["objective"], S[p]))
    if "0" not in v or any(a not in v for a in arms):
        continue
    z = v["0"]
    for a in arms:
        r = v[a]
        if "optimal" in (z["status"], r["status"]):
            L[a].setdefault(p, []).append(math.log((r["time"] + 1) / (z["time"] + 1)))
        elif z["bound"] is not None and r["bound"] is not None:
            g = lambda t: max(S[p] - t["bound"], 0) + 1e-3 * max(1, abs(S[p]))
            G[a].setdefault(p, []).append(math.log(g(r) / g(z)))
    print(f"| {p} | {q or '×1'} 種{s} | {f(z)} | " + " | ".join(f(v[a]) for a in arms) + " |")
for a in arms:
    for n, X in (("秒の比", L[a]), ("下界のギャップの比 (解けない組)", G[a])):
        m = [sum(x) / len(x) for x in X.values()]
        if len(m) > 1:
            u = sum(m) / len(m)
            se = (sum((t - u) ** 2 for t in m) / (len(m) - 1) / len(m)) ** 0.5
            print(f"{a} {n}: {math.exp(u):.3f} [{math.exp(u - 2 * se):.3f}, {math.exp(u + 2 * se):.3f}] (問題ごとの平均、{len(m)} 問・{sum(map(len, X.values()))} 組)")
print("誤答", B)

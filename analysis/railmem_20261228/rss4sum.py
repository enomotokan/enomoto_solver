"""python3 rss4sum.py: 組ごとの比 (元に対する) の幾何平均と 95% の目安。共通の時刻 (3 本とも走っている最後の時刻) までの RSS の最大も比べる"""
import json, math
R = {}
for r in map(json.loads, open("rss4.jsonl")): R[r["p"], r["T"], r["i"], r["arm"]] = r
def g(X):
    L = [math.log(x) for x in X]; m = sum(L) / len(L); s = (sum((l - m) ** 2 for l in L) / (len(L) - 1) / len(L)) ** .5 if len(L) > 1 else 0
    t = {5: 2.571, 4: 2.776, 3: 3.182}.get(len(L) - 1, 2.2); return f"{math.exp(m):.3f} [{math.exp(m - t * s):.3f}, {math.exp(m + t * s):.3f}]"
for p, T in sorted({k[:2] for k in R}):
    I = sorted({k[2] for k in R if k[:2] == (p, T)}); I = [i for i in I if all((p, T, i, a) in R for a in ("base1", "pidx", "purge"))]
    cm = lambda i: min(R[p, T, i, a]["rss"][-1][0] for a in ("base1", "pidx", "purge"))
    top = lambda i, a: max(m for t, m in R[p, T, i, a]["rss"] if t <= cm(i) + 0.3)
    for a in ("pidx", "purge"):
        print(p, T, a, len(I), "組  最大RSS", g([R[p, T, i, a]["hwm"] / R[p, T, i, "base1"]["hwm"] for i in I]), " 同じ時刻まで", g([top(i, a) / top(i, "base1") for i in I]), " 秒", g([R[p, T, i, a]["wall"] / R[p, T, i, "base1"]["wall"] for i in I]))

"""秒の表と判定 (線は README の 1 節): python secsum.py 腕 出力.jsonl...  (既定 `-` との比べ)"""
import json, math, sys
from base import cl
arm = sys.argv[1]; X = {}; n = {}
for f in sys.argv[2:]:
    for d in map(json.loads, open(f)): X[d["th"], d["v"], d["p"], d["s"], d["a"]] = d
print("| T | 版 | 問題 | 解けた 切/入 | 秒 切 | 秒 入 | 比 (秒+1) | 終わりの閉じた差 切→入 | 判定 | ノード 切 | ノード 入 | ノードの比 | LP の手間/ノードの比 | 反復/ノードの比 |\n" + "|---" * 14 + "|"); G = {}
for th, v, p in dict.fromkeys(k[:3] for k in X):
    S = [s for s in (1, 2, 3) if all((th, v, p, s, a) in X for a in ("-", arm))]
    if not S: continue
    a, b = [X[th, v, p, s, "-"] for s in S], [X[th, v, p, s, arm] for s in S]; bad = [d for d in a + b if d["status"] not in ("optimal", "time_limit")]
    if bad: print("異常", th, v, p, [(d["a"], d["s"], d["status"]) for d in bad]); continue
    ok = lambda R: sum(r["status"] == "optimal" for r in R); L = [math.log((y["time"] + 1) / (x["time"] + 1)) for x, y in zip(a, b)]; g = math.exp(sum(L) / len(L)); G.setdefault((th, v), []).extend(L)  # noqa: E731
    c = [[1.0 if r["status"] == "optimal" else cl(p, r["bound"]) for r in R] for R in (a, b)]; c = [None if None in q else sum(q) / len(q) for q in c]; u, w = ok(a), ok(b)
    d = 0 if None in c else c[1] - c[0]; j = (w > u) - (w < u) if u != w else (g <= .9) - (g >= 1.11) if u == len(S) else (d >= .01) - (d <= -.01)
    k = ["同じ", "良い", "悪い"][j]; n[th, k] = n.get((th, k), 0) + 1; n[th, "解けた"] = tuple(i + e for i, e in zip(n.get((th, "解けた"), (0, 0)), (u, w)))
    F = lambda q: "-" if q is None else f"{q:.4f}"; T = lambda R: " ".join(f"{r['time']:.1f}" for r in R)  # noqa: E731
    # ノードの数と 1 ノードの LP の手間 (根の分も含む) の、種ごとの比の幾何平均。両腕とも解けた種で、どちらも 100 ノード以上のものだけ
    E = [(x, y) for x, y in zip(a, b) if x["status"] == y["status"] == "optimal" and min(x["nodes"], y["nodes"]) >= 100 and x.get("lpt") and y.get("lpt")]
    gm = lambda f: f"{math.exp(sum(math.log(f(y) / f(x)) for x, y in E) / len(E)):.2f}" if E else "-"; N = lambda R: " ".join(str(r["nodes"]) for r in R)  # noqa: E731
    ex = f'{N(a)} | {N(b)} | {gm(lambda r: r["nodes"])} | {gm(lambda r: r["lpt"][0] / r["nodes"])} | {gm(lambda r: r["lpt"][1] / r["nodes"])}'
    print(f"| {th} | {v} | {p} | {u}/{w} | {T(a)} | {T(b)} | {g:.3f} | {F(c[0])}→{F(c[1])} | {k} | {ex} |")
print("\n", n, {k: (len(q), round(math.exp(sum(q) / len(q)), 3)) for k, q in G.items()}); O = {}
for k, d in X.items():
    if d["status"] == "optimal": O.setdefault(k[2], []).append(d["objective"])
print("最適値の食い違い", [(p, min(q), max(q)) for p, q in O.items() if max(q) - min(q) > 2e-4 * max(1, abs(max(q)))])

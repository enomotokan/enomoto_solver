"""sec.py moved の表と判定 (線は README の 2 節): python ssum.py 出力.jsonl..."""
import json, math, os, sys
D = os.path.dirname(os.path.abspath(__file__)); B = {}; X = {}
for l in open(D + "/../tab/res.jsonl"):
    r = json.loads(l)
    if r["pt"] == "a" and "arm" in r and r["zstar"] is not None: B[r["p"]] = (r["base"] + r["off_a"], r["zstar"] * r["sense"], r["sense"])
for f in sys.argv[1:]:
    for d in map(json.loads, open(f)): X[d["th"], d["p"], d["s"], "-" if d["a"] == "-" else "b"] = d
n = {}; print("T | 問題 | 種 | 解けた 切/入 | 秒 切 | 秒 入 | 比 (秒+1) | 終わりの閉じた差 切→入 | 判定\n" + "|".join(["---"] * 9))
for th, p in dict.fromkeys(k[:2] for k in X):
    S = [s for s in (1, 2, 3) if (th, p, s, "-") in X and (th, p, s, "b") in X]
    if not S: continue
    a, b = [X[th, p, s, "-"] for s in S], [X[th, p, s, "b"] for s in S]; ok = lambda R: sum(r["status"] == "optimal" for r in R)  # noqa: E731
    cl = lambda R: sum(1.0 if r["status"] == "optimal" else min(1.0, (r["bound"] * B[p][2] - B[p][0]) / (B[p][1] - B[p][0])) for r in R) / len(R)  # noqa: E731
    g = math.exp(sum(math.log((y["time"] + 1) / (x["time"] + 1)) for x, y in zip(a, b)) / len(S)); u, v = ok(a), ok(b); c, d = cl(a), cl(b)
    j = (v > u) - (v < u) if u != v else ((g <= .9) - (g >= 1.11) if u == len(S) else (d - c >= .01) - (c - d >= .01)); k = ["同じ", "良い", "悪い"][j]; n[th, k] = n.get((th, k), 0) + 1
    print(" | ".join([th, p, str(len(S)), f"{u}/{v}", " ".join(f"{r['time']:.1f}" for r in a), " ".join(f"{r['time']:.1f}" for r in b), f"{g:.3f}", f"{c:.4f}→{d:.4f}", k]))
print(n); O = {}
for k, d in X.items():
    if d["status"] == "optimal": O.setdefault(k[1], []).append(d["objective"])
for p, v in O.items():
    if max(v) - min(v) > 2e-4 * max(1, abs(max(v))): print("最適値の食い違い", p, min(v), max(v))
print("異常", [(k, d["status"]) for k, d in X.items() if d["status"] not in ("optimal", "time_limit")])

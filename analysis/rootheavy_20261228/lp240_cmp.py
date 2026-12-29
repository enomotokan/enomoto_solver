"""lp240.jsonl の 1T の 3 腕 (def = 二段解法だけ、xo = 内点法 + クロスオーバー、hi = HiGHS) のまとめ: python3 lp240_cmp.py [def の腕] [xo の腕] [hi の腕]
結論 (最適・実行不能・非有界) が出なければ上限の秒で数える。大きさの組は、def と xo の速い方の秒で分ける (どちらかの秒で分けると、分けた側に偏る)"""
import json, math, sys, collections
from pathlib import Path
A = sys.argv[1:] or ["def", "xo", "hi"]; d = collections.defaultdict(dict)
for l in open(Path(__file__).with_name("lp240.jsonl")): r = json.loads(l); d[r["p"]][r["arm"]] = r
ok = lambda r: r["st"].lower() in ("optimal", "infeasible", "unbounded")
t = lambda r: min(r["t"], float(r["tl"])) if ok(r) else float(r["tl"])
P = {p: v for p, v in d.items() if all(a in v for a in A)}
g = lambda Q, f, b, s: math.exp(sum(math.log((f(v) + s) / (t(v[b]) + s)) for v in Q) / len(Q)) if Q else float("nan")
best = lambda v: min(t(v[a]) for a in A[:-1])
print(f"{len(P)} 問。解けた数", {a: sum(ok(v[a]) for v in P.values()) for a in A})
for n, lo, hi in (("全部", 0, 1e9), ("1 秒未満", 0, 1), ("1〜30 秒", 1, 30), ("30 秒超", 30, 1e9)):
    Q = [v for v in P.values() if lo <= best(v) < hi]
    print(f"{n} {len(Q)} 問: " + "  ".join(f"{a}/{b} (秒+1) {g(Q, lambda v: t(v[a]), b, 1):.3f} (秒+10) {g(Q, lambda v: t(v[a]), b, 10):.3f}" for a, b in ((A[1], A[0]), (A[0], A[-1]), (A[1], A[-1])) if a != b) + f"  理想/{A[0]} {g(Q, best, A[0], 1):.3f} {g(Q, best, A[0], 10):.3f}  解けた {[sum(ok(v[a]) for v in Q) for a in A]}")
o = [(p, v) for p, v in P.items() if sum(ok(v[a]) for a in A[:2]) == 1]; print("片方だけ解けた:", [(p, [a for a in A[:2] if ok(v[a])]) for p, v in o])
bad = [(p, v[a]["obj"], v[b]["obj"]) for p, v in P.items() for a, b in ((A[0], A[1]), (A[0], A[-1]), (A[1], A[-1])) if v[a]["st"].lower() == v[b]["st"].lower() == "optimal" and abs(v[a]["obj"] - v[b]["obj"]) > 1e-6 * max(1, abs(v[a]["obj"]))]; print("目的値の食い違い", bad, "状態の食い違い", [p for p, v in P.items() if len({v[a]["st"].lower() for a in A if ok(v[a])}) > 1])
if "-v" not in sys.argv:
    for p, v in sorted(P.items(), key=lambda x: -best(x[1])):
        if max(t(v[a]) for a in A) >= 5: print(p, *(f"{a} {t(v[a]):.1f}{'' if ok(v[a]) else '*'}" for a in A))

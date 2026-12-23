"""ceil_cuts.md 3 節: 天井の感度。python3 arm_ceil.py res_arm*.jsonl
甘い天井 = 同じ 3 種で腕を選んで同じ 3 種で測る (揺れも得に数えるので、実際より良く出る)。一つ抜きは arm_ana.py と同じ。1 問ずつ抜いた時の値と、
同じ道筋の組の秒の散らばり (0.5 秒以上の組) も出す。"""
import json, math, sys
R = {(r["problem"], r["seed"], r["tag"][3:]): r["result"] for f in sys.argv[1:] for r in map(json.loads, open(f))}
t = lambda r: min(r.get("time") or 300, 300) + 10 if r["status"] == "optimal" else 310
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x)); S = (1, 2, 3)
for n, A in (("候補 1", ("pl3", "pl12")), ("候補 2", ("ml25", "ml100"))):
    P = sorted({p for p, s, a in R if a == A[0]})
    q = lambda p, s, a: t(R[p, s, a]) / t(R[p, s, "def"])
    pick = lambda p, ss: min(("def",) + A, key=lambda a: gm([t(R[p, s, a]) for s in ss]))
    loo = {p: gm([q(p, s, pick(p, [x for x in S if x != s])) for s in S]) for p in P}
    ins = {p: gm([q(p, s, pick(p, S)) for s in S]) for p in P}
    side = {p: [tuple(q(p, s, a) < 1 for s in S) for a in A] for p in P}
    print(n, "一つ抜き", round(gm(loo.values()), 3), "甘い天井", round(gm(ins.values()), 3), {p: (pick(p, S), round(v, 2)) for p, v in ins.items() if v < 1})
    d = sorted((round(gm([v for x, v in loo.items() if x != p]), 3), p) for p in P); print("  1 問抜いた一つ抜き: 最小", d[0], "最大", d[-1])
    for i, a in enumerate(A): print(f"  {a}: 3 種とも速い", [p for p in P if all(q(p, s, a) < .95 for s in S)], "3 種とも遅い", [p for p in P if all(q(p, s, a) > 1.05 for s in S)])
    print("  両側とも 3 種の平均で遅い", sum(all(gm([q(p, s, a) for s in S]) > 1.05 for a in A) for p in P), "両側とも速い", sum(all(gm([q(p, s, a) for s in S]) < .95 for a in A) for p in P))
v = sorted(R[p, s, a]["time"] / R[p, s, "def"]["time"] for p, s, a in R if a != "def" and R[p, s, a]["status"] == R[p, s, "def"]["status"] == "optimal" and R[p, s, a]["nodes"] == R[p, s, "def"]["nodes"] and R[p, s, "def"]["time"] > .5)
print("同じ道筋の組の生の秒の比", len(v), [round(x, 2) for x in v])

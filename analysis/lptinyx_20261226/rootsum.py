"""根だけの形の 28 問のまとめ: python3 rootsum.py <結果.jsonl> ...。根の LP の秒の比 (0.1 秒ずらしの相乗平均、区間は問題で引き直す bootstrap の 95%) と、時間切れの時点の解・下界の勝ち負け (相対差 1e-4 超)。最小化の問題とみなす (値は手元の記録のまま)。"""
import json, math, random, sys, collections
P = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); P[r["problem"]][r["tag"].split("_")[0]] = r["result"]
g = random.Random(1)
def gm(v):
    b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return f"{len(v)} 問 {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}]"
L = {p: (a["def"].get("root_lp_time"), a["root"].get("root_lp_time")) for p, a in P.items()}
L = {p: v for p, v in L.items() if None not in v}
lr = {p: math.log((r + .1) / (d + .1)) for p, (d, r) in L.items()}
print("根の LP の比 全部:", gm(list(lr.values())))
for t in (60, 100): print(f"  既定で {t} 秒以上:", gm([lr[p] for p in lr if L[p][0] >= t]), " 秒の和 %.0f → %.0f" % tuple(sum(L[p][i] for p in lr if L[p][0] >= t) for i in (0, 1)))
print("  1 割以上速い:", [p for p in lr if lr[p] < math.log(.9)]); print("  1 割以上遅い:", [p for p in lr if lr[p] > math.log(1.1)])
print("  根の LP の値の相対差 1e-9 超:", [(p, a["def"]["root_lp_value"], a["root"]["root_lp_value"]) for p, a in P.items() if None not in (a["def"].get("root_lp_value"), a["root"].get("root_lp_value")) and abs(a["def"]["root_lp_value"] - a["root"]["root_lp_value"]) > 1e-9 * max(1, abs(a["def"]["root_lp_value"]))])
for k, s in (("objective", 1), ("bound", -1)):
    w = collections.defaultdict(list)
    for p, a in P.items():
        d, r = a["def"].get(k), a["root"].get(k)
        if d is None and r is None: w["両方なし"].append(p); continue
        if d is None or r is None: w["根だけ" if d is None else "既定"].append(p + "(片方だけ)"); continue
        e = (r - d) * s / max(1e-9, abs(d)); w["同じ" if abs(e) <= 1e-4 else "根だけ" if e < 0 else "既定"].append(f"{p}({abs(e):.1%})")
    print({"objective": "解", "bound": "下界"}[k], "が良い側:")
    for x, v in w.items(): print("  ", x, len(v), v if x != "同じ" else "")
print("解の最初の秒が片方だけ:", [p for p, a in P.items() if (a["def"].get("first_solution_time") is None) != (a["root"].get("first_solution_time") is None)])

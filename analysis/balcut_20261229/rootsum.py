"""root.jsonl の集計: カットが出た問題の、根の終わりの下界と手間 (腕 0・1・f)。python3 rootsum.py"""
import json
D = {}
for l in open("root.jsonl"): r = json.loads(l); D.setdefault((r["key"][0], r["key"][2]), {})[r["key"][3][:-2]] = r
end = lambda r: next(((float(x[2]), float(x[3])) for x in r["form"] if x[0] == "root cuts end"), (None, None))
same = tot = 0; print("| 問題 | 種 | カット 1・f | 下界 0 → 1 → f | 手間の比 1・f |\n|---|---|---|---|---|")
for (p, q), a in sorted(D.items()):
    if not {"0", "1", "f"} <= a.keys(): continue
    tot += 1; c = [a[k]["cuts"] for k in "1f"]; e = {k: end(a[k]) for k in "01f"}
    if not any(c):
        if len({(e[k][0], a[k]["status"]) for k in e}) == 1: same += 1
        else: print("カット 0 なのに違う", p, q, e, [a[k]["status"] for k in e])
        continue
    w = [f"{e[k][1] / e['0'][1]:.2f}" if e[k][1] and e["0"][1] else "—" for k in "1f"]; print(f"| {p} | {q[1:]} | {c[0]}・{c[1]} | " + " → ".join("—" if e[k][0] is None else f"{e[k][0]:.7g}" for k in "01f") + f" | {w[0]}・{w[1]} |")
print(f"\n{tot} 組のうち、カットが 1 本も出ず根の終わりの下界が 3 つの腕で同じ: {same}")

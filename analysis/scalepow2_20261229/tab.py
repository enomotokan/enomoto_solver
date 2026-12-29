"""it.py の表と、入 (1) ÷ 切 (0) の反復の比の幾何平均: python3 tab.py <jsonl> [腕 x] [腕 y] (x ÷ y、既定 1 0)"""
import json, math, sys
R = [json.loads(l) for l in open(sys.argv[1])]; x, y = (sys.argv[2:4] + ["1", "0"])[:2] if len(sys.argv) > 3 else ("1", "0")
D = {(r["p"], r["q"], r["a"]): r for r in R}; K = [(p, q) for p, q in dict.fromkeys((r["p"], r["q"]) for r in R) if (p, q, x) in D and (p, q, y) in D]
L = []; same = 0; ts = [0, 0]
if len(K) < 40: print(f"| 問題 | 並べ替え | {y} | {x} | 比 |\n|---|---|---|---|---|")
for p, q in sorted(K):
    a, b = D[p, q, x], D[p, q, y]; ok = a.get("status") == b.get("status") == "optimal"
    if ok and abs(a["obj"] - b["obj"]) > 1e-6 * max(1, abs(a["obj"])): print("目的値が違う", p, q, a["obj"], b["obj"])
    ts[0] += a.get("status") != "optimal"; ts[1] += b.get("status") != "optimal"
    if not ok: continue
    r = (a["it"] + 10) / (b["it"] + 10); same += a["it"] == b["it"]; L.append((math.log(r), p, q, b["it"], a["it"]))
    if len(K) < 40: print(f"| {p} | {q} | {b['it']} | {a['it']} | {r:.2f} |")
v = [l[0] for l in L]; m = sum(v) / len(v); se = (sum((t - m) ** 2 for t in v) / max(1, len(v) - 1) / len(v)) ** .5
print(f"\n{len(v)} 組: 比の幾何平均 {math.exp(m):.3f} (±1 標準誤差 {math.exp(m - se):.3f}〜{math.exp(m + se):.3f})、同じ反復 {same}、多い {sum(t > 0 for t in v)}・少ない {sum(t < 0 for t in v)}、反復の合計 {y} {sum(l[3] for l in L)} → {x} {sum(l[4] for l in L)}、最適で終わらず {x} {ts[0]}・{y} {ts[1]}")
if len(K) >= 40: print("大きく増えた:", [(l[1], l[2], l[3], l[4]) for l in sorted(L)[::-1][:8]]); print("大きく減った:", [(l[1], l[2], l[3], l[4]) for l in sorted(L)[:8]])

"""python3 tab_lz4.py [札の頭 lz4]: DSE_LAZY の 4T の表 (既定 → t)。働いた回数はログの DSE_LAZY の行から"""
import json, sys, gzip, re, math
T = sys.argv[1] if len(sys.argv) > 1 else "lz4"
R = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open("res.jsonl")) if r["tag"] in (T + "_0", T + "_t")}
MAXP = set(); f = lambda v: "-" if v is None else f"{v:.8g}"
def cmp(a, b, sgn):  # b が良ければ 1 (sgn=1 は大きいほど良い)
    if a is None or b is None: return (b is not None) - (a is not None)
    if abs(a - b) <= 1e-6 * max(1, abs(a)): return 0
    return 1 if (b - a) * sgn > 0 else -1
print("| 問題 | 種 | 状態・秒 (既定 → t) | 仕上げの回数 (t) | ノード | 解 | 下界 |\n|---|---|---|---|---|---|---|")
c = {"解": [0, 0, 0], "下界": [0, 0, 0]}; ns = []
for (p, s, t), a in sorted(R.items()):
    if t != T + "_0" or (p, s, T + "_t") not in R: continue
    b = R[(p, s, T + "_t")]
    z = gzip.open(f"logs/{T}_t_{p}_s{s}_t4_ours.log.gz", "rt").read(); m = re.findall(r"DSE_LAZY: solves (\d+)", z)
    o, d = cmp(a.get("objective"), b.get("objective"), -1), cmp(a.get("bound"), b.get("bound"), 1)
    c["解"][o] += 1; c["下界"][d] += 1; w = {1: " 良", -1: " **悪**", 0: ""}
    ns.append(math.log((b["nodes"] + 1) / (a["nodes"] + 1)))
    print(f"| {p} | {s} | {a['status']} {a['time']:.0f} → {b['status']} {b['time']:.0f} | {m[-1] if m else '?'} | {a['nodes']} → {b['nodes']} | {f(a.get('objective'))} → {f(b.get('objective'))}{w[o]} | {f(a.get('bound'))} → {f(b.get('bound'))}{w[d]} |")
print(f"\n{len(ns)} 組。" + "、".join(f"{k}: 良 {v[1]}・悪 {v[-1]}・同じ {v[0]}" for k, v in c.items()) + f"。ノードの比の幾何平均 {math.exp(sum(ns)/len(ns)):.2f}")

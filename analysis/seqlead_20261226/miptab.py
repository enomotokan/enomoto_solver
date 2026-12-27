"""mipab.py の行の集計: python miptab.py <jsonl>。sl (SAME+LEAD) / d (既定) の、秒 (+1) と手間 (tick) の幾何平均の比、解けた数、答えの食い違い、差の大きい順の表。比べる腕は環境変数 ARM (既定 sl。tk・s など)"""
import json, math, os, sys
from collections import defaultdict
D = defaultdict(dict)
for l in open(sys.argv[1]):
    j = json.loads(l); D[j["name"], j["seed"]][{os.environ.get("ARM", "sl"): "sl"}.get(j["arm"], "-" if j["arm"] != "d" else "d")] = j
P = {k: v for k, v in D.items() if "d" in v and "sl" in v}
ok = lambda j: j["status"] == "optimal" and j["time"] <= 600
def gm(x, nm):
    if not x: return
    m = sum(x) / len(x); s = math.sqrt(sum((a - m) ** 2 for a in x) / max(1, len(x) - 1) / len(x)); print(f"{nm}: {math.exp(m):.3f} [{math.exp(m-1.96*s):.3f}, {math.exp(m+1.96*s):.3f}] n={len(x)}")
B = {k: v for k, v in P.items() if ok(v["d"]) and ok(v["sl"])}
def byq(f, V):
    g = defaultdict(list)
    for (p, _), v in V.items(): g[p].append(f(v))
    return [sum(a) / len(a) for a in g.values()]
T = lambda v: math.log((v["sl"]["time"] + 1) / (v["d"]["time"] + 1)); K = lambda v: math.log(v["sl"]["tick"] / v["d"]["tick"])
print("組", len(P), "解けた数 d", sum(ok(v["d"]) for v in P.values()), "sl", sum(ok(v["sl"]) for v in P.values()), "両方", len(B))
gm(byq(T, B), "秒の比 (問題ごと、両方解けた組)"); BK = {k: v for k, v in B.items() if v["d"].get("tick") and v["sl"].get("tick")}; gm(byq(K, BK), "手間の比 (同)")
print("道筋が同じ (ノードと手間の差 1% 未満):", sum(v["d"]["nodes"] == v["sl"]["nodes"] and abs(K(v)) < .01 for v in BK.values()), "/", len(BK))
for k, v in P.items():
    a, b = v["d"], v["sl"]
    if ok(a) and ok(b) and abs(a["obj"] - b["obj"]) > 1e-5 * max(1, abs(a["obj"])): print("食い違い", k, a["obj"], b["obj"])
    if ok(a) != ok(b) or not {a["status"], b["status"]} <= {"optimal", "time_limit", "infeasible"}: print("解けた側が違う/異常", k, a["status"], a.get("time"), b["status"], b.get("time"))
print("問題 種 | 秒 d sl | 手間 d sl | 節 d sl | 根 d sl | 勝ち d sl")
for k, v in sorted(P.items(), key=lambda t: -abs(K(t[1])) if t[1]["d"].get("tick") and t[1]["sl"].get("tick") else 0)[:int(sys.argv[2]) if len(sys.argv) > 2 else 30]:
    a, b = v["d"], v["sl"]; print(*k, "|", a["time"], b["time"], "|", *(f"{x['tick']:.1f}" if x["tick"] else None for x in (a, b)), "|", a["nodes"], b["nodes"], "|", a["root"], b["root"], "|", a["won"], b["won"])

# slow7 (P58 1T で 0.3.1 より遅かった 7 問) の集計: tip/v031 の (秒+10) 比、t 95% 区間、勝ち負け、ノード比
import json, math, sys, collections
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 34: 2.032}  # t 分布 97.5% 点
path = sys.argv[1] if len(sys.argv) > 1 else "analysis/worse031_20261223/res_slow7.jsonl"
R = collections.defaultdict(dict)
for l in open(path):
    d = json.loads(l); r = d["result"]
    R[(d["problem"], d["seed"])][d["arm"]] = r
def ci(xs):
    n = len(xs); m = sum(xs)/n
    if n < 2: return m, m, m
    s = math.sqrt(sum((x-m)**2 for x in xs)/(n-1)); h = T975[n-1]*s/math.sqrt(n)
    return m, m-h, m+h
probs = sorted({p for p, _ in R}, key=lambda p: ["30n20b8","mas74","timtab1","qiu","eil33-2","mas76","pk1"].index(p))
allr = []
print(f"{'問題':10s} {'比':>6s} {'95%区間':>16s} 勝/負/同 {'ノード比':>7s} 解けた(v031/tip) 各種の比")
for p in probs:
    lr, ln, w, lo, eq, sv, st = [], [], 0, 0, 0, 0, 0; per = []
    for s in range(1, 6):
        a, b = R[(p, s)]["v031"], R[(p, s)]["tip"]
        x = math.log((b["time"]+10)/(a["time"]+10)); lr.append(x); allr.append(x); per.append(math.exp(x))
        ln.append(math.log(max(b["nodes"],1)/max(a["nodes"],1)))
        sv += a["status"] == "optimal"; st += b["status"] == "optimal"
        if abs(x) < math.log(1.02): eq += 1
        elif x < 0: w += 1
        else: lo += 1
    m, l, h = ci(lr); nm = math.exp(sum(ln)/5)
    print(f"{p:10s} {math.exp(m):6.3f} [{math.exp(l):.3f}, {math.exp(h):.3f}] {w}/{lo}/{eq} {nm:7.3f} {sv}/{st} " + " ".join(f"{v:.2f}" for v in per))
m, l, h = ci(allr)
print(f"{'全35':10s} {math.exp(m):6.3f} [{math.exp(l):.3f}, {math.exp(h):.3f}]")
print("\n各行: 問題 種 v031(状態 秒 ノード) tip(状態 秒 ノード)")
for p in probs:
    for s in range(1, 6):
        a, b = R[(p, s)]["v031"], R[(p, s)]["tip"]
        print(f"{p:10s} {s} {a['status'][:3]} {a['time']:7.1f} {a['nodes']:8d} | {b['status'][:3]} {b['time']:7.1f} {b['nodes']:8d}")

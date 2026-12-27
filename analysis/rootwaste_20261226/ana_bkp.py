"""BINV_KEEP の P58 の比べ (res_bkp.jsonl)。種ごとに: 解けた数、両方解けた問題の (秒+10) の幾何平均の比 (入/切) と 95% の幅 (正規近似)、
同じノード数・目的値の問題の数、比の大きい (悪い) 順の上位"""
import json, math, sys
R = {}
for l in open("res_bkp.jsonl"):
    r = json.loads(l); R[(r["problem"], r["seed"], r["tag"])] = r["result"]
for s in sorted({k[1] for k in R}):
    lr = []; same = 0; so = sn = 0; rows = []
    for (p, ss, tag) in list(R):
        if ss != s or tag != "bkp_off" or (p, s, "bkp_on") not in R: continue
        o, n = R[(p, s, "bkp_off")], R[(p, s, "bkp_on")]
        so += o["status"] == "optimal"; sn += n["status"] == "optimal"
        if o["status"] == n["status"] == "optimal":
            x = math.log((n["time"] + 10) / (o["time"] + 10)); lr.append(x); rows.append((x, p, o["time"], n["time"], o["nodes"], n["nodes"]))
            same += (o["nodes"], o["objective"]) == (n["nodes"], n["objective"])
    k = len(lr); m = sum(lr) / max(k, 1); sd = (sum((x - m) ** 2 for x in lr) / max(k - 1, 1)) ** 0.5; h = 1.96 * sd / max(k, 1) ** 0.5
    print(f"種 {s}: 解けた 切 {so} / 入 {sn}; 両方解けた {k} 問の比 {math.exp(m):.3f} [{math.exp(m-h):.3f}, {math.exp(m+h):.3f}]; ノード・目的値が同じ {same} 問")
    for x, p, a, b, na, nb in sorted(rows, reverse=True)[:5]: print(f"   悪い順 {p:24} {a:6.1f} → {b:6.1f} 秒  ノード {na} → {nb}")
    for x, p, a, b, na, nb in sorted(rows)[:3]: print(f"   良い順 {p:24} {a:6.1f} → {b:6.1f} 秒  ノード {na} → {nb}")

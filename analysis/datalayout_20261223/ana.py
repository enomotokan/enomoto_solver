"""ab.py の結果のまとめ: python3 ana.py <jsonl>。組 (問題, 種) ごとに道筋の一致 (ノード・目的値・下界・ticks の total・lp_iters) と、
秒の比 (new / base、各腕の回の平均。時間切れはノード/秒の比の逆) を出し、組の比の幾何平均と、組を引き直すブートストラップの 95% を出す。"""
import json, collections, math, random, sys
R = [json.loads(l) for l in open(sys.argv[1])]
g = collections.defaultdict(list)
for r in R: g[(r["problem"], r["seed"])].append(r)
lr = []; same_all = True
for k in sorted(g):
    v = g[k]
    sig = {(x["result"].get("status"), x["result"].get("nodes"), x["result"].get("objective"), x["result"].get("bound"), x["ticks_total"], x["lp_iters"]) for x in v}
    same = len(sig) == 1; same_all &= same
    tl = v[0]["result"].get("status") != "optimal"
    def m(a):
        xs = [x for x in v if x["arm"] == a]
        if tl: return sum(x["result"]["time"] / max(x["result"]["nodes"], 1) for x in xs) / len(xs)  # 時間切れは 1 ノードあたりの秒
        return sum(x["result"]["time"] for x in xs) / len(xs)
    if any(x["arm"] == "B" for x in v) and any(x["arm"] == "N" for x in v):
        r = m("N") / m("B"); lr.append(math.log(r))
        print(f"{k[0]} s{k[1]}: {'道筋一致' if same else '道筋が違う'} {'(時間切れ、ノードあたり)' if tl else ''} 比 {r:.3f}  base {[round(x['result']['time'],2) for x in v if x['arm']=='B']} new {[round(x['result']['time'],2) for x in v if x['arm']=='N']} nodes {v[0]['result'].get('nodes')}")
rng = random.Random(0); bs = sorted(math.exp(sum(rng.choice(lr) for _ in lr) / len(lr)) for _ in range(20000))
print(f"全 {len(lr)} 組: 比の幾何平均 {math.exp(sum(lr)/len(lr)):.3f} [{bs[500]:.3f}, {bs[19499]:.3f}]、道筋 {'すべて一致' if same_all else '違う組あり'}")

"""分担表 2・3 (r3・yR・r4 と def) の集計: python analysis/lcgbank1t_20261210/summ2.py res2_*.jsonl res3_*.jsonl
- (集合, 種) ごと、腕 (r3・yR) ごとに 腕/def の秒の比 (幾何平均、問題単位のブートストラップの 95% 区間。秒は 1 秒で下を切り、時間切れは上限の 2 倍)、
  解けた数 (最適・実行不能)、答えの食い違い (どちらも最適で目的値が違う)、比が 1.3 倍を超えるか 1/1.3 未満の問題を出す。"""
import json, math, random, sys, collections
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        if l.strip():
            r = json.loads(l); R[(r["set"], r["seed"], r["problem"])][r["cfg"].split("_")[0]] = r
def sec(r):
    x = r["result"]
    return max(1.0, x["time"]) if x.get("status") in ("optimal", "infeasible") else 2.0 * r["tl"]
def solved(r): return r["result"].get("status") in ("optimal", "infeasible")
grp = collections.defaultdict(list)
for k, v in R.items():
    grp[k[:2]].append((k[2], v))
random.seed(1)
for g, items in sorted(grp.items()):
    for a in [x for x in ("r3", "yR", "r4", "r5", "r6") if any(x in v for _, v in items)]:
        rows = [(p, v[a], v["def"]) for p, v in items if a in v and "def" in v]
        lr = [math.log(sec(x) / sec(d)) for _, x, d in rows]
        bs = sorted(math.exp(sum(random.choice(lr) for _ in lr) / len(lr)) for _ in range(2000))
        bad = [p for p, x, d in rows if x["result"].get("status") == "optimal" == d["result"].get("status") and abs(x["result"]["objective"] - d["result"]["objective"]) > 1e-6 * (1 + abs(d["result"]["objective"]))]
        big = [(p, round(sec(x), 1), round(sec(d), 1)) for p, x, d in rows if sec(x) / sec(d) > 1.3 or sec(x) / sec(d) < 1 / 1.3]
        print(f"{g[0]} 種{g[1]} {a}/def n={len(rows)} {math.exp(sum(lr)/len(lr)):.3f} [{bs[50]:.3f}, {bs[1950]:.3f}] 解けた {sum(solved(x) for _,x,_ in rows)}・{sum(solved(d) for _,_,d in rows)} 食い違い {bad}")
        print("   差の大きい問題 (腕, def):", big)

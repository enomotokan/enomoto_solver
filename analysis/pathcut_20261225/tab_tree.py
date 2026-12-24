"""木の比べの表: python3 tab_tree.py <結果.jsonl> [--rows] 。比は def を 1 とした (秒+10) の幾何平均、区間は問題を単位にした bootstrap の 95%。
解き終えない走は制限時間で数える。「同じ道筋を 1」は、両腕とも解き終え、ノード数・目的値・根の下界が同じ組の比を 1 とする。"""
import json, math, random, sys
from collections import defaultdict
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R[r["p"], r["seed"], r["arm"]] = r
KEY = ("status", "objective", "nodes", "root_bound"); OK = ("optimal", "infeasible")
def sec(r): return min(r["result"].get("time") or r["wall"], r["tl"]) if r["result"]["status"] in OK else r["tl"]
def same(a, b): return a["result"]["status"] in OK and all(a["result"].get(k) == b["result"].get(k) for k in KEY)
arms = list(dict.fromkeys(k[2] for k in R)); arms.remove("def")
def line(name, arm, drop, one):
    g = defaultdict(list)
    for (p, s, a), b in R.items():
        if a == "def" and p not in drop and (p, s, arm) in R:
            t = R[p, s, arm]; g[p].append(0.0 if one and same(b, t) else math.log((sec(t) + 10) / (sec(b) + 10)))
    v = [sum(x) / len(x) for x in g.values()]
    if not v: return
    rnd = random.Random(1); B = sorted(sum(rnd.choices(v, k=len(v))) / len(v) for _ in range(10000))
    print(f"{arm:7s} {name:28s} 問 {len(v):3d}  比 {math.exp(sum(v)/len(v)):.3f}  [{math.exp(B[250]):.3f}, {math.exp(B[9749]):.3f}]")
if "--rows" in sys.argv:
    for p, s in dict.fromkeys(k[:2] for k in R):
        print(f"{p:24s} s{s} " + " | ".join(f"{a} {R[p,s,a]['result']['status'][:7]} {sec(R[p,s,a]):.0f}s n{R[p,s,a]['result'].get('nodes')} obj {R[p,s,a]['result'].get('objective') or math.nan:.7g} bd {R[p,s,a]['result'].get('best_bound') or math.nan:.7g} 根 {R[p,s,a]['result'].get('root_bound') or math.nan:.7g}" for a in ["def", *arms] if (p, s, a) in R))
T = {"mc11", "timtab1", "noswot"}
for a in arms:
    for one in (False, True):
        for nm, d in (("全部", set()), ("mc11・timtab1・noswot 抜き", T), ("さらに 10teams 抜き", T | {"10teams"})): line(nm + (" (同じ道筋=1)" if one else ""), a, d, one)
    pr = [(R[p, s, "def"], R[p, s, a]) for p, s, x in R if x == "def" and (p, s, a) in R]
    ok = lambda r: r["result"]["status"] in OK
    print(f"{a}: 組 {len(pr)}、解けた def {sum(ok(x) for x, _ in pr)} / {a} {sum(ok(y) for _, y in pr)}、同じ道筋 {sum(same(x, y) for x, y in pr)}、crash {sum(y['result']['status'] == 'crash' for _, y in pr)}")

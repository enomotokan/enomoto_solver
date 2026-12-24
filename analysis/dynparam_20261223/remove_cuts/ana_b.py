"""束 B の集計: python3 ana_b.py 種,種 [結果 ...] [base=比べる相手の腕] [arms=腕,腕]。比は (秒+10) の相乗平均 (時間切れは上限 300)、区間は問題ごとの bootstrap。"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent; BASE = next((x[5:] for x in sys.argv if x.startswith("base=")), "def"); ARMS = next((x[5:].split(",") for x in sys.argv if x.startswith("arms=")), ["b1", "b2", "b2n", "def2"]); sys.argv = [x for x in sys.argv if "=" not in x]; S = sys.argv[1].split(","); F = sys.argv[2:] or [D / "res_b.jsonl"]
R = {(r["tag"], r["problem"], str(r["seed"])): r for f in F for r in map(json.loads, open(f))}
NOISY = {"mc11", "timtab1", "noswot"}
def ok(r): return r["result"]["status"] in ("optimal", "infeasible")
def sec(r): return min(r["wall"], 300) if ok(r) else 300
def nodes(r): return r["result"].get("nodes", r["result"].get("node_count"))
def gm(d): return math.exp(sum(d) / len(d))
def ci(by):
    k = list(by); rnd = random.Random(1); v = []
    for _ in range(4000):
        x = [y for p in (rnd.choice(k) for _ in k) for y in by[p]]; v.append(gm(x))
    v.sort(); return v[100], v[3899]
for a in ARMS:
    for s in [None] + S if len(S) > 1 else S:
        by, same, rows, st = {}, {}, [], [0, 0]
        for (t, p, sd), r in R.items():
            if t != "rmb_" + a or sd not in S or (s and sd != s): continue
            b = R.get(("rmb_" + BASE, p, sd))
            if not b: continue
            x = math.log((sec(r) + 10) / (sec(b) + 10)); by.setdefault(p, []).append(x); st[0] += ok(b); st[1] += ok(r)
            eq = nodes(r) == nodes(b) and ok(r) and ok(b); same.setdefault(p, []).append(0.0 if eq else x); rows.append((math.exp(x), p, sd, round(sec(b)), round(sec(r)), nodes(b), nodes(r)))
            if ok(r) and ok(b) and r["result"]["objective"] is not None and abs(r["result"]["objective"] - b["result"]["objective"]) > 1e-4 * max(1, abs(b["result"]["objective"])): print("!! 目的値", a, p, sd, b["result"]["objective"], r["result"]["objective"])
        if not rows: continue
        f = lambda d: "%.3f [%.3f, %.3f]" % (gm([y for v in d.values() for y in v]), *ci(d))
        print(f"== {a} 種 {s or '+'.join(S)}: {len(rows)} 対、比 {f(by)}、同じ道筋を 1 と数えて {f(same)}、揺れの 3 問を除いて {f({p: v for p, v in by.items() if p not in NOISY})}、さらに 10teams も除いて {f({p: v for p, v in same.items() if p not in NOISY | {"10teams"}})} (同じ道筋は 1)、解けた {st[0]} → {st[1]}、ノード数同じ {sum(r[5] == r[6] for r in rows)}")
        rows.sort()
        if s or len(S) == 1:
            for r in rows[:7] + rows[-9:]: print("   %.2f %s 種%s %s→%s 秒 ノード %s→%s" % r)

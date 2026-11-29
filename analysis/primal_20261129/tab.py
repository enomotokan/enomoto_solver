"""lpbench_*.jsonl の集計: 設定ごとの解けた数、時間のずらし幾何平均 (ずらし 0.01 秒、全設定が解けた問題)、主単体法の反復・戻りの数。
python tab.py lpbench_netlib_simplex.jsonl [...]"""
import json, math, sys, collections, statistics
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[r["problem"]].setdefault(r["cfg"], []).append(r["result"])
cfgs = sorted({c for v in R.values() for c in v})
ok = lambda rs: all(r.get("status") in ("optimal", "infeasible", "unbounded") for r in rs)
t = lambda rs: statistics.median(r["time"] for r in rs)
both = [p for p, v in R.items() if all(c in v and ok(v[c]) for c in cfgs)]
print(f"問題 {len(R)}、全設定が解けた {len(both)}")
for c in cfgs:
    sol = sum(1 for v in R.values() if c in v and ok(v[c]))
    g = math.exp(sum(math.log(t(R[p][c]) + 0.01) for p in both) / max(1, len(both))) - 0.01
    tot = sum(t(R[p][c]) for p in both)
    print(f"{c:8s} 解けた {sol:3d}  ずらし幾何平均 {g:.4f} 秒  合計 {tot:.1f} 秒")
fb = [p for p, v in R.items() if any(r.get("prof", {}).get("fallback") for r in v.get("primal", []))]
print("主単体法から双対単体法へ戻った:", len(fb), fb[:20])
bad = [(p, v["primal"][0].get("status"), v.get("def", [{}])[0].get("status")) for p, v in R.items() if "primal" in v and not ok(v["primal"])]
print("主単体法で解けなかった:", bad)
# 目的値の食い違い
for p, v in R.items():
    if "primal" in v and "def" in v and ok(v["primal"]) and ok(v["def"]):
        a, b = v["primal"][0].get("obj"), v["def"][0].get("obj")
        if a is not None and b is not None and abs(a - b) > 1e-6 * (1 + abs(b)):
            print("目的値の食い違い", p, a, b)
print("\n比 (主単体法 / 既定、HiGHS 主 / HiGHS 双対) の大きい順 (時間 > 0.05 秒)")
rows = []
for p in both:
    v = R[p]
    rows.append((t(v["primal"]) / max(t(v["def"]), 1e-3), p, t(v["def"]), t(v["primal"]), t(v.get("highs", v["def"])), t(v.get("hprimal", v["def"])),
                 v["primal"][0].get("prof", {}).get("p1_iters"), v["primal"][0].get("prof", {}).get("p2_iters"), v["def"][0].get("prof", {}).get("iters"),
                 v.get("hprimal", [{}])[0].get("iters"), v.get("highs", [{}])[0].get("iters")))
rows.sort(reverse=True)
print("問題 | 既定 | 主 | HiGHS 双対 | HiGHS 主 | 主の反復 (1 段+2 段) | 既定の反復 | HiGHS 主・双対の反復")
for r in rows:
    if max(r[2], r[3]) > 0.05:
        print(f"{r[1]} | {r[2]:.3f} | {r[3]:.3f} | {r[4]:.3f} | {r[5]:.3f} | {r[6]}+{r[7]} | {r[8]} | {r[9]}・{r[10]}")

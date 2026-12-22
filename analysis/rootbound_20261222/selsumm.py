"""選び方の比べ (jobs_sel.json) の集計: python3 selsumm.py res_sel*.jsonl
問題 × 種ごとの秒 (時間切れは上限) と、腕ごとの (秒+10) の幾何平均の比 (既定に対して、種ごと・全体)"""
import json, math, sys, collections
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); res = r["result"]
        t = res["time"] if res.get("status") in ("optimal", "infeasible") else r["tl"]
        R[(r["problem"], r["seed"])][r["tag"].replace("sel_", "")] = t
arms = ["def", "0", "A", "B"]
for (p, s), v in sorted(R.items()):
    print(f"{p:18s} s{s} " + " ".join(f"{a}:{v[a]:6.1f}" if a in v else f"{a}:     -" for a in arms))
for a in arms[1:]:
    for sd in sorted({s for _, s in R}) + [None]:
        lr = [math.log((v[a] + 10) / (v["def"] + 10)) for (p, s), v in R.items() if a in v and "def" in v and (sd is None or s == sd)]
        if lr: print(f"{a} 種 {sd or '全'}: {len(lr)} 組 {math.exp(sum(lr) / len(lr)):.3f}")

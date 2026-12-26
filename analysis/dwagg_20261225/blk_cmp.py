"""def と、ほかの札を (問題, 種) ごとに比べる: python3 blk_cmp.py res_blk.jsonl [res_….jsonl …]"""
import json, math, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l); R.setdefault((d["problem"], d["threads"], d["seed"]), {})[d["tag"]] = d["result"]
L = {}
for k in sorted(R):
    a = R[k].get("def")
    if not a: continue
    for t, b in R[k].items():
        if t == "def": continue
        same = (a["nodes"], a["objective"], a["bound"]) == (b["nodes"], b["objective"], b["bound"])
        r = (b["time"] + 1) / (a["time"] + 1); L.setdefault(t, {}).setdefault(k[0], []).append(r)
        print(*k, t, f'{a["time"]:.2f} -> {b["time"]:.2f} ({r:.3f})', f'nodes {a["nodes"]} -> {b["nodes"]}', a["status"], b["status"], a["objective"], b["objective"], a["bound"], b["bound"], "同じ道筋" if same else "")
g = lambda v: math.exp(sum(map(math.log, v)) / len(v))
for t, d in L.items():
    print("##", t, "比 (1 秒足した幾何平均)", {p: round(g(v), 3) for p, v in d.items()}, "全体", round(g([x for v in d.values() for x in v]), 3))

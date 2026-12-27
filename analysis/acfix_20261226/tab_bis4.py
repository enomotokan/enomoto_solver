"""python3 tab_bis4.py res.jsonl ... : mushroom-best 4T の腕ごとの秒・ノード数・中央値"""
import json, statistics as st, sys
d = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); q = r["result"]
        if r["threads"] == 4: d.setdefault(r["tag"] + r["problem"].replace("mushroom-best", ""), {})[r["seed"]] = (round(q.get("time") or 0), q.get("nodes"), round(q.get("root_bound") or 0, 4), q["status"][:4])
for t, v in d.items(): print(t, dict(sorted(v.items())), "中央値", st.median(x[0] for x in v.values()))

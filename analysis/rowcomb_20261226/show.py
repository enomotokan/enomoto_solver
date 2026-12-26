#!/usr/bin/env python3
"""desk.jsonl を読みやすく出す (問題ごと、腕ごと)"""
import json, sys
from pathlib import Path
for l in open(Path(__file__).with_name("desk.jsonl")):
    d = json.loads(l)
    if len(sys.argv) > 1 and d["p"] not in sys.argv[1:]: continue
    b = d["base"]; print(f'\n== {d["p"]} nnz {d["nnz"]} ダイブ {d["dives"]} 覚え {d["learn"]} 基準 {b} 解 {d["sol"]} 切った {d["cuts_solution"]} {d["secs"]}秒')
    for k, r in d["res"].items():
        i = d["info"].get(k)
        if i and not i["rows"]: continue
        if i is None and not d["info"][k[:-2]]["rows"]: continue
        print(f'{k:8s} 根 {d["root"][k]} 締め整 {r["tight_int"]:.0f} 締め {r["tight"]:.0f} 行止 {r["dead"]}+根{r.get("dead_root",0)} (LP可 {d["dead_lp_ok"][k]}) 節点 {r["nodes_hit"]} 手間比 {r["work"]/max(1,b["work"]):.2f}', {a: v for a, v in i.items() if a != "conf"} if i else "")
        if i and "conf" in i: print("         conf", {a: [v[q] for q in ("rows2", "pairs", "new1", "probed", "newp", "newx")] for a, v in i["conf"].items()}, "説明", d["expl"].get(k))

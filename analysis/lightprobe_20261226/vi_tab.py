#!/usr/bin/env python3
"""vi.jsonl の集計。0 でない問題だけを出し、最後に問題の数を出す"""
import json
from pathlib import Path
D = list({d["p"]: d for d in map(json.loads, open(Path(__file__).with_name("vi.jsonl")))}.values()); A = ("rows", "obj", "clq")
print("問題 | 表 | 節点 (うち行き止まり 伝播/LP) | 根で新しく締まる 0-1/他: rows obj clq | ノード: 新しく締まる節点 rows/obj/clq | LP の解を切る節点 | LP より先に見つけた行き止まり | ダイブで初めての締め (obj) 0-1/他 | 手間 ÷ 元の伝播 rows/obj/clq")
cnt = {a: [0] * 5 for a in A}; bad = []
for d in D:
    if "base" not in d: print(d["p"], d.get("note")); continue
    b = d["base"]; r = [d["root_" + a] for a in A]
    if any(d["cuts_solution"].values()): bad.append(d["p"])
    for a in A:
        q = d[a]; f = (d["root_" + a]["bin"] + d["root_" + a]["other"] > 0 or not d["root_" + a]["ok"], q["nodes"] > 0, q["xcut"] > 0, q["xcut"] >= 0.05 * max(1, b["nodes"]) and q["xcut"] > 0, q["dead_early"] > 0)
        for i, x in enumerate(f): cnt[a][i] += x
    if any(q["bin"] + q["other"] or not q["ok"] for q in r) or any(d[a]["nodes"] + d[a]["dead"] for a in A):
        g = lambda k: "/".join(str(d[a][k]) for a in A); print(d["p"], "|", d["table"], "|", f'{b["nodes"]} ({b["dead_prop"]}/{b["dead_lp"]})', "|", " ".join(f'{q["bin"]}/{q["other"]}' if q["ok"] else "矛盾" for q in r), "|", g("nodes"), "|", g("xcut"), "|", g("dead_early"), "|", f'{d["obj"]["dvbin"]}/{d["obj"]["dvother"]}', "|", "/".join(f'{d[a]["vi"]/max(1,b["work"]):.0f}' for a in A))
print("問題の数", len(D), "| 腕: [根で出る, ノードで出る, LP の解を切る, 切る節点が 5% 以上, LP より先の行き止まり]", cnt, "| 解を切った問題", bad)

#!/bin/bash
# 道筋の一致: 元の版 (BASE)・この版の札なし・札あり を 1T で解き、ノード数・値・下界を並べる。ここでは秒を見ないので 3 腕を並べて回す
cd "$(dirname "$0")"
for a in base off sh; do python3 run.py path_$a.jsonl timtab1,dcmulti,pg,qnet1,neos5,csched008,bppc8-02,piperout-08,assign1-5-8:1:${1:-60}:1:$a > /dev/null & done; wait
python3 - <<'P'
import json
R={}
for a in ("base","off","sh"):
    for l in open(f"path_{a}.jsonl"):
        r=json.loads(l); q=r["res"] or {}; R.setdefault(r["key"][0],{})[a]=(q.get("status"),q.get("nodes"),q.get("objective"),q.get("bound"))
for p,v in R.items(): print(p, "札なし", "一致" if v["base"]==v["off"] else "違う", "札あり", "一致" if v["base"]==v["sh"] else "違う", v["base"], v["off"] if v["base"]!=v["off"] else "", v["sh"] if v["base"]!=v["sh"] else "")
P

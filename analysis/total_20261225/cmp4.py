#!/usr/bin/env python3
"""neos5 4T の 4 腕 (旧・先端・先端+RMB5=0・先端+NOCONST=0) を種ごとに組にして比べる。使い方: python3 cmp4.py"""
import json, math
from cmp2 import D, ci
N = {"old": "旧", "tip": "先端", "tip:ENOMOTO_MIP_RMB5=0": "RMB5=0", "tip:ENOMOTO_MIP_NOCONST=0": "NOCONST=0"}
r = {(x["s"], N[x["a"]]): x["result"] for x in map(json.loads, open(D / "res_total.jsonl")) if x["p"] == "neos5" and x["th"] == 4 and x["a"] in N}
assert all(x["status"] == "optimal" and abs(x["objective"] - 15) < 1e-6 for x in r.values())
for s in range(8, 24): print(s, *(f"{a} {r[s, a]['time']:.1f}s/{r[s, a]['nodes']}" for a in N.values()))
for lo, hi in ((8, 16), (16, 24), (8, 24), (2, 24)):
    for a, b in (("先端", "旧"), ("RMB5=0", "旧"), ("NOCONST=0", "旧"), ("RMB5=0", "先端"), ("NOCONST=0", "先端")):
        S = [s for s in range(lo, hi) if (s, a) in r and (s, b) in r]
        if len(S) < hi - lo: continue
        print(f"種 {lo}〜{hi - 1} {a} ÷ {b}: 秒", ci([math.log((r[s, a]['time'] + 10) / (r[s, b]['time'] + 10)) for s in S]), "節", ci([math.log(r[s, a]['nodes'] / r[s, b]['nodes']) for s in S]), "遅い", sum(r[s, a]['time'] > r[s, b]['time'] for s in S), "/", len(S))

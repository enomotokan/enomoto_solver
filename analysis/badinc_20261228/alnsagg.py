#!/usr/bin/env python3
"""4 回目の集計: 終わりの値・ノード・木の ALNS-CP の回数/改善/手間。python3 alnsagg.py 種,…"""
import glob, gzip, json, re, sys
from pathlib import Path
D = Path(__file__).parent; S = [int(s) for s in sys.argv[1].split(",")]; R = {}
for f in sorted(D.glob("res_d*.jsonl")):
    for l in open(f): d = json.loads(l); R[d["problem"], d["seed"], d["tag"][:-4]] = d["result"]
for (p, s, a), r in sorted(R.items(), key=lambda t: (t[0][0], t[0][1], ["def", "g", "gt"].index(t[0][2]))):
    if s not in S: continue
    n = ok = 0; tk = 0.0; v = []
    for l in gzip.open(D / f"logs/{a}4_t1_{p}_s{s}_ours.log.gz", "rt", errors="replace"):
        m = re.search(r"ALNS-CP tid 0 \S+ .* improved (true|false) .*dtick ([\d.]+)", l)
        if m: n += 1; tk += float(m[2]); ok += m[1] == "true"
    print(f"{p:24s} s{s} {a:4s} {r.get('status')} {r.get('objective'):.6g} 下界 {r.get('bound'):.6g} ノード {r.get('nodes')} ALNS {n} 回 改善 {ok} 手間 {tk:.0f}")

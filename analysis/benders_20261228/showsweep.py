#!/usr/bin/env python3
"""python3 showsweep.py [sweep.jsonl|sweep2.jsonl]。README 10 節の線で数える。240 問の印は count.jsonl と同じ見分け (../instsets_20261203/raw の benchmark の表)"""
import json, glob, collections, sys
from pathlib import Path
D = Path(__file__).resolve().parent
S240 = {l.split(".mps")[0].strip() for f in glob.glob(str(D / "../instsets_20261203/raw/*bench*")) for l in open(f, errors="ignore") if ".mps" in l}
C = {c["problem"]: c for c in map(json.loads, open(D / "count.jsonl"))}
R = collections.defaultdict(dict)
for r in map(json.loads, open(D / (sys.argv[1] if len(sys.argv) > 1 else "sweep.jsonl"))): R[r["problem"] + (f"/q{r['perm']}" if "perm" in r else "")][r["how"]] = r
K = collections.defaultdict(list)
for p, d in R.items():
    if len(d) < 2: K["片方だけ"].append((p, "")); continue
    a, b = d["full"], d["1"]
    if "error" in a or "error" in b: K["誤り・時間切れ"].append((p, f"元 {a.get('error', '可')[-60:]!r} 分解 {b.get('error', '可')[-60:]!r}")); continue
    f = lambda r: "証明" if r["done"] else "-" if r["closed"] is None else f"{r['closed']:.3f}"
    t = f"{f(a)}/{f(b)} 秒 {a['secs']:.1f}/{b['secs']:.1f} 節 {a['nodes']}/{b['nodes']} 下界 {a['bound']:.6g}/{b['bound']:.6g} LP {a['lp']:.6g} 部品 {C[p.split('/')[0]]['comps']} 分解の根 {b['root_end']} 根の秒 {a['root_secs']:.2f}/{b['root_secs']:.2f} loose {a.get('loose')}/{b.get('loose')}"
    if a["done"] and b["done"]:
        k = "両方 1 秒未満" if max(a["secs"], b["secs"]) < 1 else "勝ち" if b["secs"] <= a["secs"] / 2 else "負け" if a["secs"] <= b["secs"] / 2 else "分け"
    elif a["done"] or b["done"]: k = "勝ち" if b["done"] else "負け"
    elif a["closed"] is None or b["closed"] is None: k = "最適値なし"
    else: g = b["closed"] - a["closed"]; k = "勝ち" if g >= .05 else "負け" if g <= -.05 else "分け"
    K[k].append((p, t))
print("240 問の表の数", len(S240))
for k, v in K.items():
    print(f"\n== {k}: {len(v)} (240 問 {sum(p.split("/")[0] in S240 for p, _ in v)})")
    for p, t in sorted(v): print(" *" if p.split("/")[0] in S240 else "  ", p, t)

"""perm47.jsonl (piperout-08・widden を ×1・q4〜q7、種 1・2、1T・300 秒) の表: python3 perm47.py"""
import json, math
from pathlib import Path
R = {(r["p"], r["s"], r["a"]): r for r in map(json.loads, open(Path(__file__).with_name("perm47.jsonl")))}
G = {}
for (p, s, a), e in sorted(R.items()):
    if a != "pge" or (p, s, "pg") not in R: continue
    d = R[p, s, "pg"]; x = e["time"] / d["time"]; b, _, q = p.partition("__"); G.setdefault((b, "q4〜q7" if q else "×1"), []).append(math.log(x))
    print(f"{b} {q or '×1'} 種{s} 既定 {d['status']} {d['nodes']} {d['time']:.1f} {d['obj']} / pge {e['status']} {e['nodes']} {e['time']:.1f} {e['obj']} 比 {x:.2f} 働き {e['fired']}")
for k, v in G.items():
    m = sum(v) / len(v); se = (sum((y - m) ** 2 for y in v) / max(len(v) - 1, 1) / len(v)) ** .5
    print(*k, len(v), f"本 比の幾何平均 {math.exp(m):.2f} [{math.exp(m - 2 * se):.2f}, {math.exp(m + 2 * se):.2f}] (±2 標準誤差)")

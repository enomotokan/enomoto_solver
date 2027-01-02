"""やり直しの得の出所の表: python3 otab.py → otab.md (origin.jsonl)"""
import json, collections
from common import *
from shape import pct
d = collections.defaultdict(dict)
for r in map(json.loads, open(D / "origin.jsonl")): d[r["problem"], r["seed"]][r["arm"]] = r
o = ["| 問題 | 種 | 腕 | 閉じ % | 隙間 % | 解 | 節 | やり直し (強制/自然) |", "|---|---|---|---|---|---|---|---|"]
for (p, s), v in sorted(d.items()):
    for a in ("def", "force", "nocut", "alt"):
        r = v.get(a)
        if not r: continue
        b, z = r["bound"], r["obj"]; g = None if z is None or b is None else 100 * abs(z - b) / max(abs(z), 1e-10)
        o.append(f"| {short(p)} | {s} | {a} | {pct(p, b):.1f} | {'解なし' if g is None else f'{g:.2f}'} | {z if z is None else f'{z:.6g}'} | {r['nodes']} | {len(r['forced'])} / {r['natural']} |")
(D / "otab.md").write_text("\n".join(o) + "\n"); print("\n".join(o))

"""OBJUB の 3 腕の表: python3 patab.py → patab.md (pa18.jsonl)。pa・ctl は列の詰めが切れているので、def との差はかけ直しの差ではない (README)。
niemur・blp-ic98 は得の出所用で判断の数に入れない"""
import json, collections
from common import *
from shape import pct
d = collections.defaultdict(dict)
for r in map(json.loads, open(D / "pa18.jsonl")): d[r["problem"], r["seed"]][r["arm"]] = r
SRC = ("niemur", "blp-ic98")
def gap(r):
    b, z = r["bound"], r["obj"]
    return None if z is None or b is None else 100 * abs(z - b) / max(abs(z), 1e-10)
f = lambda g: "解なし" if g is None else f"{g:.2f}"
o = ["| 問題 | 種 | 閉じ % def / ctl / pa | 隙間 % def / ctl / pa | 節 def / ctl / pa | かけ直し ctl / pa |", "|---|---|---|---|---|---|"]
cnt = collections.defaultdict(collections.Counter)
for (p, s), v in sorted(d.items()):
    if len(v) < 3: continue
    rs = [v[a] for a in ("def", "ctl", "pa")]; c = []
    for r in rs: c.append(pct(p, r["bound"]) if r["bound"] is not None else float("nan"))
    g = [gap(r) for r in rs]; n = [len([l for l in r["objub"] if "presolving again" in l]) for r in rs]
    o.append(f"| {short(p)} | {s} | {' / '.join(f'{x:.1f}' for x in c)} | {' / '.join(map(f, g))} | {' / '.join(str(r['nodes']) for r in rs)} | {n[1]} / {n[2]} |")
    if any(k in p for k in SRC): continue
    for nm, i, j in (("pa-def", 2, 0), ("ctl-def", 1, 0), ("pa-ctl", 2, 1)):
        x = c[i] - c[j]; cnt[nm + " 閉じ (±1 点)"]["良" if x > 1 else "悪" if x < -1 else "同"] += 1
        a, b = (1e9 if t is None else t for t in (g[i], g[j]))
        cnt[nm + " 隙間 (±5%)"]["良" if a < .95 * b else "悪" if a > 1.05 * b else "同"] += 1
o += ["", "| 比べ (niemur・blp-ic98 を除く) | 良 | 同 | 悪 |", "|---|---|---|---|"]
o += [f"| {k} | {c['良']} | {c['同']} | {c['悪']} |" for k, c in cnt.items()]
(D / "patab.md").write_text("\n".join(o) + "\n"); print("\n".join(o))

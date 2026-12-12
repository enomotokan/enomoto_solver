"""res.jsonl をまとめる: python summ.py [res.jsonl]。問題 × 印ごとに、種ごとの (状態・秒・根の下界・ノード数・勝ち) と、解けた数・秒の幾何平均 (時間切れは上限の秒)。"""
import json, math, re, sys
from collections import defaultdict
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "res.jsonl") if l.strip()]
by = defaultdict(dict)
for r in rows:
    by[(r["problem"], r["tag"])][r["seed"]] = r
probs = list(dict.fromkeys(r["problem"] for r in rows))
tags = ["base", "rr", "rrc"]
def win(r):
    for k in r["keep"]:
        m = re.search(r"-> (copy|main) wins", k)
        if m:
            return m.group(1)
    for k in r["keep"]:
        if "no other optimal vertex" in k:
            return "noalt"
    return "-" if r["tag"] != "base" else ""
for p in probs:
    print(p)
    for t in tags:
        d = by.get((p, t), {})
        cells = []
        for s in sorted(d):
            R = d[s]["result"]
            st = "opt" if R.get("status") == "optimal" else ("inf" if R.get("status") == "infeasible" else "TL" if R.get("status") == "time_limit" else R.get("status"))
            rb = R.get("root_bound")
            cells.append(f"s{s} {st} {R.get('time') or 0:6.1f}s rb={rb if rb is None else f'{rb:.6g}'} n={R.get('nodes')} {win(d[s])}")
        print(f"  {t:4s} " + (" | ".join(cells)).rstrip())
print()
print("印     解けた/回  秒の幾何平均 (時間切れ = 上限)")
for t in tags:
    rs = [r for r in rows if r["tag"] == t]
    if not rs:
        continue
    ok = sum(r["result"].get("status") in ("optimal", "infeasible") for r in rs)
    secs = [max(1.0, r["result"].get("time") or r["tl"]) if r["result"].get("status") in ("optimal", "infeasible") else r["tl"] for r in rs]
    g = math.exp(sum(math.log(x) for x in secs) / len(secs))
    print(f"{t:5s}  {ok}/{len(rs)}  {g:.1f}")

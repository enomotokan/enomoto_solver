"""P58 4T の ENUMPAR の害のまとめ: 並列が動く問題 (out/p58_act.json) と動かない問題に分けて、札 ÷ 既定の時間の比 (1 秒ずらしの幾何平均と ±2 標準誤差)"""
import json, math, os
from collections import defaultdict
O = os.path.dirname(os.path.abspath(__file__)) + "/out/"
act = json.load(open(O + "p58_act.json")); d = defaultdict(dict)
for f in ("p58_both.jsonl", "p58_enumpar.jsonl"):
    for l in open(O + f):
        r = json.loads(l); d[r["p"], r["sd"]][r["arm"]] = r
d = {k: v for k, v in d.items() if len(v) == 2}
def gm(n, ks):
    g = defaultdict(list)
    for k in ks: g[k[0]].append(math.log((d[k]["B"]["t"] + 1) / (d[k]["A"]["t"] + 1)))
    L = [sum(x) / len(x) for x in g.values()]
    if len(L) < 2: return
    m = sum(L) / len(L); s = (sum((x - m) ** 2 for x in L) / (len(L) - 1) / len(L)) ** .5
    print(f"{n}: {len(L)} 問 {len(ks)} 組 比 {math.exp(m):.3f} [{math.exp(m - 2 * s):.3f}, {math.exp(m + 2 * s):.3f}] 最適 {sum(d[k]['A']['st'] == 'optimal' for k in ks)}→{sum(d[k]['B']['st'] == 'optimal' for k in ks)}")
print("並列が動く", sum(1 for v in act.values() if v), "動かない", sum(1 for v in act.values() if not v))
gm("動かない 種1", [k for k in d if not act[k[0]]])
for s in "123": gm("動く 種" + s, [k for k in d if act[k[0]] and k[1] == s])
gm("動く 種2・3", [k for k in d if act[k[0]] and k[1] != "1"]); gm("動く 全部", [k for k in d if act[k[0]]])
for p in sorted(act):
    ks = [k for k in sorted(d) if k[0] == p]
    if act[p]: print(f"  {p:22s} 塊 {act[p]:5d}", " ".join(f"{d[k]['A']['t']:.1f}→{d[k]['B']['t']:.1f}" + ("*" if "time_limit" in (d[k]["A"]["st"], d[k]["B"]["st"]) else "") for k in ks))

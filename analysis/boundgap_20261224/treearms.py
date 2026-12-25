"""木の 8 問の腕の比べ。python3 treearms.py <res_tree.jsonl>。g = |最適値 − 下界| / max(1, |最適値|)。
縮み = (g 既定 − g 腕) / (g 既定 − g HiGHS)、同じ種どうし"""
import json, sys
from collections import defaultdict
from rate import solu
D = defaultdict(dict)
for l in open(sys.argv[1]):
    r = json.loads(l); D[(r["problem"], r["seed"])][r["tag"]] = r
A = ["tr_d", "tr_bb", "tr_sb", "tr_cut", "tr_h", "tr_hoff"]
print("| 問題 | 種 | 既定 | DFSBB | 試しの分枝 | 木のカット | HiGHS | HiGHS 再スタートなし | 縮み DFSBB・試し・カット | 解の g 既定・DFSBB・試し・カット・HiGHS |\n|---|---|---|---|---|---|---|---|---|---|")
for (p, s), x in sorted(D.items()):
    v = float(solu["glass4" if p.startswith("glass4") else p]["value"]); g = lambda t, k="bound": abs(v - float(x[t]["result"][k])) / max(1, abs(v)) if t in x and x[t]["result"].get(k) is not None else None
    if "tr_d" not in x: continue
    c = [f"{g(t):.4g} ({x[t]['result']['nodes']})" if g(t) is not None else "-" for t in A]; d = g("tr_d") - g("tr_h")
    z = "・".join(f"{(g('tr_d') - g(t)) / d:.0%}" if g(t) is not None and d > 1e-6 else "-" for t in ("tr_bb", "tr_sb", "tr_cut"))
    print(f"| {p} | {s} | " + " | ".join(c) + f" | {z} | " + "・".join(f"{g(t, 'objective'):.3g}" if g(t, "objective") is not None else "-" for t in ("tr_d", "tr_bb", "tr_sb", "tr_cut", "tr_h")) + " |")

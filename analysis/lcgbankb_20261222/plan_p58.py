"""P58 1T の b・d・ac の比べの分担表を作る (HEAD5 の依頼 2026-12-22)。(問題, 種) を 1 単位にして、同じ単位の 3 腕は同じ台で回す。
見積りは analysis/slow_coll_20261219/treerows/res_p58bc_s0・s1.jsonl の abc_t1 (今の既定に近い 1T 600 秒) の秒 × 3 腕。大きい順に、いちばん空いた台へ。
使い方: python3 plan_p58.py → shards_p58.json"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
T = {}
for k in (0, 1):
    for l in open(WT / f"analysis/slow_coll_20261219/treerows/res_p58bc_s{k}.jsonl"):
        r = json.loads(l)
        if r["cfg"] == "abc_t1":
            T[r["problem"]] = min(600.0, r["result"]["time"]) + 5.0
HOSTS = ["Ei45", "Jhri", "J2UA"]
units = sorted(((p, s) for p in PROBS for s in (1, 2)), key=lambda u: -T[u[0]])
load = {h: 0.0 for h in HOSTS}; sh = {h: [] for h in HOSTS}
for p, s in units:
    h = min(HOSTS, key=lambda h: load[h])
    sh[h].append([p, s]); load[h] += 3 * T[p]
json.dump({"build": "9abdf0d5d", "arms": ["b", "d", "ac"], "tl": 600, "shards": sh}, open(D / "shards_p58.json", "w"), indent=1)
for h in HOSTS:
    print(h, len(sh[h]), round(load[h] / 3600, 2), "時間 (見積り)")

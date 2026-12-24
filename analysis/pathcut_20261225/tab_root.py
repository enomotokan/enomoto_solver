"""根の比べの表: python3 tab_root.py <hroot の jsonl> <root.py の jsonl>... 。札ごとに 5 ラウンド目の後と最初のループの終わりの下界を出す"""
import json, sys
from collections import defaultdict
H = {}
for l in open(sys.argv[1]):
    r = json.loads(l); H[r["tag"], r["p"]] = r["obj"]
O = defaultdict(dict); T = []; PS = []
for f in sys.argv[2:]:
    for l in open(f):
        r = json.loads(l)
        if r["seed"] != 1: continue
        O[r["p"]][r["tag"]] = r
        if r["tag"] not in T: T.append(r["tag"])
        if r["p"] not in PS: PS.append(r["p"])
g = lambda v: "-" if v is None else f"{v:.7g}"
print("| 問題 | HiGHS パス 5 | HiGHS 全部 5 | " + " | ".join(f"{t} 5 / 終" for t in T) + " |"); print("|---" * (len(T) + 3) + "|")
for p in PS:
    h = [g(H[t, p][min(5, len(H[t, p]) - 1)]) if H.get((t, p)) else "-" for t in ("path", "all")]
    c = []
    for t in T:
        r = O[p].get(t)
        if not r: c.append("-"); continue
        rd = r["rounds"]; c.append(f"{g(rd[min(4, len(rd) - 1)][3]) if rd else '-'} / {g(r['obj1'])}" + ("" if r["stat"] == "ok" else f" ({r['stat']})"))
    print("| " + " | ".join([p] + h + c) + " |")

"""既定と p・a・e の道筋を比べる: 解けた問題はノード数・目的値、時間切れの問題は暫定解の並び (値・ノード) の共通の長さで見る"""
import gzip, json, re
from collections import defaultdict
L = lambda f: [json.loads(l) for l in open(f)]
B = {r["problem"]: r for r in L("res_p58def.jsonl")}; T = defaultdict(list)
def inc(t, p): return re.findall(r"new incumbent (\S+) at node (\d+)", gzip.open(f"logs/{t}_{p}_t1_s1.log.gz", "rt", errors="replace").read())
for r in sorted(L("res_p58arm.jsonl"), key=lambda r: (r["tag"], r["problem"])):
    p, t = r["problem"], r["tag"]; b, a = B[p]["result"], r["result"]
    i, j = inc("p58def", p), inc(t, p); k = min(len(i), len(j))
    if b["status"] == a["status"] == "optimal": same = b["nodes"] == a["nodes"] and i == j
    else: same = i[:k] == j[:k]
    T[t].append(same)
    print(f"{t:5s} {p:22s} {'同じ' if same else '変わる'}  {b['status']} {b['nodes']} {b['objective']} {b.get('time', 0):.1f} -> {a['status']} {a['nodes']} {a['objective']} {a.get('time', 0):.1f}  暫定解 {len(i)}/{len(j)}")
for t, v in T.items(): print(t, "走らせた", len(v), "変わる", sum(not x for x in v))

"""python3 cmp_nodes.py 新.jsonl 旧.jsonl... : 同じ (問題・種・スレッド・RMB5) の走でノード数を比べる (診断が道筋を変えないかの確かめ)。時間切れは除く"""
import json, sys
key = lambda r: (r["problem"], r["seed"], r["threads"], r["env"].get("ENOMOTO_MIP_RMB5", ""))
old = {}
for f in sys.argv[2:]:
    for r in map(json.loads, open(f)):
        if not set(r["env"]) - {"ENOMOTO_MIP_RMB5", "ENOMOTO_MIP_RANKDIAG"}: old.setdefault(key(r), []).append(r["result"])
ok = ng = 0
for r in map(json.loads, open(sys.argv[1])):
    a = r["result"]
    for b in old.get(key(r), []):
        if a.get("status") != "optimal" or b.get("status") != "optimal": continue
        if a.get("nodes") == b.get("nodes"): ok += 1
        else: ng += 1; print("違う", key(r), a.get("nodes"), b.get("nodes"))
print("一致", ok, "不一致", ng)

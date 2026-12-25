import json,sys
R=[json.loads(l) for l in open(sys.argv[1])]; k=("nodes","it","obj"); same=0
for n,r in R:
    a,b=r["0"],r["1"]
    if a["status"]==b["status"]=="optimal": ok=all(a[x]==b[x] for x in k); t="解けた"
    else: ok="nl" in r and all(r["02"][x]==r["12"][x] for x in k); t="区切り %s"%r.get("nl"); a,b=(r.get("02",a),r.get("12",b))
    same+=ok
    if not ok: print(n,t,[a.get(x) for x in ("status",*k,"bound","time")],[b.get(x) for x in ("status",*k,"bound","time")], "元", [(r[v]["status"],r[v].get("obj"),r[v].get("bound")) for v in "01"])
print("全",len(R),"道筋が同じ",same)

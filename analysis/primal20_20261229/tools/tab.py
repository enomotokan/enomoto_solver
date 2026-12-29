import json
from collections import defaultdict
D=defaultdict(dict)
for l in open("/home/user/p20/subres.jsonl"):
    r=json.loads(l)
    if r.get("fail"): D[r["p"]][(r["nb"],float(r["f"]))]="落"; continue
    if not r["ref"].startswith(r["p"]): continue
    o,ro=r["obj"],r["refobj"]
    if o is None: s="解なし"+("(不能)" if r["status"]=="infeasible" else "")
    else:
        g=(o-ro)/max(abs(ro),1e-9); s=("◯%.0f"%r["last"] if g<1e-4 else "%.1f%%@%.0f"%(100*g,r["last"] or 0))
    s+=" n%d"%r["nodes"]
    if r["nb"]=="lpok": s+=" 固定%.0f%%"%(100*r["fixed"]/r["nint"])
    D[r["p"]][(r["nb"],r["f"])]=s
K=[("rand",.1),("rand",.3),("rand",.5),("rand",.7),("rand",.9),("graph",.1),("graph",.3),("graph",.5),("graph",.7),("graph",.9),("lpok",0.0)]
print("|問題|"+"|".join(f"{a}{b}" for a,b in K)+"|")
for p in D: print("|"+p+"|"+"|".join(str(D[p].get(k,"")) for k in K)+"|")

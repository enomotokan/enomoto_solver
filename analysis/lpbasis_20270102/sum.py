import json,math,sys
from collections import defaultdict
D=defaultdict(lambda:defaultdict(list))
for r in map(json.loads,open(sys.argv[1])): D[(r["p"],r["pm"],r["th"])][r["arm"]].append(r)
hit={"cont1","cont11","qap15","neos3","scpm1","graph40-40"}; L=[]
for k,a in D.items():
    if k[0] in hit: continue
    b=[x["t"] for x in a["base"]]; l=[x["t"] for x in a["li"]]
    q=(sum(l)/len(l)+10)/(sum(b)/len(b)+10) if b else 1.0; L.append((q,k))
    if b: print(k,"%.3f"%q,[x for x in l],b)
print("n",len(L),"gm %.4f"%math.exp(sum(math.log(q) for q,_ in L)/len(L)),"max",max(L),"bad",sum(r["bad"] for a in D.values() for v in a.values() for r in v))

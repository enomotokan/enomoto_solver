import json,math,random,sys,collections
R=collections.defaultdict(dict)
for l in open(sys.argv[1]): r=json.loads(l); R[r["name"],r["seed"]][r["arm"]]=r
for a in ("vE","noHIDE","noMERGE","noROWS","v34"):
    K=[k for k in R if a in R[k] and "vE" in R[k]]
    if not K: continue
    Q=[math.log((R[k][a].get("time",60)+1)/(R[k]["vE"].get("time",60)+1)) for k in K]; g=random.Random(1)
    P=sorted({k[0] for k in K}); D={p:[q for k,q in zip(K,Q) if k[0]==p] for p in P}
    def m(ps): v=[q for p in ps for q in D[p]]; return math.exp(sum(v)/len(v))
    b=sorted(m(g.choices(P,k=len(P))) for _ in range(2000)); X=[R[k][a] for k in K]
    print(a,len(K),"比(+1)",round(m(P),3),"[%.3f, %.3f]"%(b[50],b[1949]),"秒和",round(sum(x.get("time",60) for x in X)),"最適",sum(x["status"]=="optimal" for x in X),"誤り",sum(x["bad"] for x in X),"crash",sum(x["status"]=="crash" for x in X))

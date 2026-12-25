import json,sys,math,random
for f in sys.argv[1:]:
    d={}
    for l in open(f):
        j=json.loads(l); r=j["result"] or {"status":"FAIL","time":0,"objective":None,"nodes":0}; d.setdefault(j["problem"],{})[j["arm"]]=r
    d={p:v for p,v in d.items() if len(v)==2}
    L=[math.log((v["new"]["time"]+10)/(v["old"]["time"]+10)) for v in d.values()]
    g=random.Random(1); B=sorted(sum(g.choice(L) for _ in L)/len(L) for _ in range(5000))
    ok=lambda a:sum(v[a]["status"]=="optimal" for v in d.values())
    print(f.split("/")[-1],"問",len(d),"解けた 旧/新",ok("old"),ok("new"),"(秒+10)の比 %.3f [%.3f, %.3f]"%tuple(map(math.exp,(sum(L)/len(L),B[125],B[4875]))),"秒の和 %.0f %.0f"%tuple(sum(v[a]["time"] for v in d.values()) for a in("old","new")))
    for p,v in d.items():
        o,n=v["old"],v["new"]; q=(n["time"]+10)/(o["time"]+10)
        bad=o["status"]==n["status"]=="optimal" and abs(o["objective"]-n["objective"])>1e-6*max(1,abs(o["objective"]))
        if o["status"]!=n["status"] or bad or abs(math.log(q))>.15 or "five" in f: print("  ",p,o["status"],n["status"],"秒 %.1f %.1f"%(o["time"],n["time"]),"節",o["nodes"],n["nodes"],o["objective"],n["objective"],"値違い" if bad else "")

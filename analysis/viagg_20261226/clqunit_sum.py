import json,math
from statistics import mean
R={}
for l in open("clqunit_time.jsonl"):
    r=json.loads(l); R.setdefault((r["t"],r["p"]),{}).setdefault(r["seed"],{})[r["arm"]]=r
ok=lambda r:r["st"] in("optimal","infeasible")
for t in "14":
    print("==",t,"T 解けた 切/入",[ (sum(ok(v[s]["off"]) for (tt,p),v in R.items() if tt==t and s in v),sum(ok(v[s]["on"]) for (tt,p),v in R.items() if tt==t and s in v)) for s in "123"])
    L=[]
    for (tt,p),v in R.items():
        if tt!=t: continue
        a=[]
        for s in sorted(v):
            o,n=v[s]["off"],v[s]["on"]
            if ok(o) and ok(n): a.append("%.2f"%(n["secs"]/o["secs"])); 
            else: a.append(("S" if ok(o) else "T")+("S" if ok(n) else "T")+" 界%+.3g%%"%(100*(n["best_bound"]-o["best_bound"])/max(1,abs(o["best_bound"]))))
        q=mean(math.log((v[s]["on"]["secs"]+10)/(v[s]["off"]["secs"]+10)) for s in v)
        L.append(q); print(p,a,"(秒+10) の比 %.3f"%math.exp(q))
    L.sort(); m=mean(L); sd=(sum((x-m)**2 for x in L)/(len(L)-1))**.5/len(L)**.5
    print("問題ごとの (秒+10) の比の幾何平均 %.3f 標準誤差 %.3f 速い %d 遅い %d"%(math.exp(m),sd,sum(x<-.02 for x in L),sum(x>.02 for x in L)))

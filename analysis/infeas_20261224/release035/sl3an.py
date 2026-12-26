import json,math
S="/tmp/claude-0/s/879952414304/scratchpad/o35/slow3.jsonl"; D={(r["n"],r["v"],r["k"]):r for r in map(json.loads,open(S))}
T={9:2.262,19:2.093}
for n in ("30n20b8","neos-911970"):
    for nm,K in (("既定の種",range(10)),("種 11〜20",range(10,20)),("全部",range(20))):
        K=[k for k in K if all((n,v,k) in D for v in ("v34","v35B","v35f"))]; print(n,nm,len(K),"組 解けた",{v:sum(D[n,v,k]["status"]=="optimal" for k in K) for v in ("v34","v35B","v35f")},"平均秒",{v:round(sum(D[n,v,k]["time"] for k in K)/len(K),1) for v in ("v34","v35B","v35f")},"片付け",sum(D[n,"v35f",k]["guard"] for k in K),"値",sorted({round(D[n,v,k]["obj"],6) for v in ("v34","v35B","v35f") for k in K}))
        for a,b in (("v35B","v34"),("v35f","v34"),("v35f","v35B")):
            L=[math.log((D[n,a,k]["time"]+10)/(D[n,b,k]["time"]+10)) for k in K]; m=sum(L)/len(L); se=(sum((x-m)**2 for x in L)/(len(L)-1)/len(L))**.5; t=T.get(len(L)-1,2.2); print("   %s/%s %.3f [%.3f, %.3f] 速い %d/%d"%(a,b,math.exp(m),math.exp(m-t*se),math.exp(m+t*se),sum(x<0 for x in L),len(L)))

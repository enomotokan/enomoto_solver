import json,math,random,sys
S=json.load(open("/home/user/enomoto_solver/analysis/rel240g_20261228/solu.json"))
R={(r["set"],r["th"],r["problem"],r["ver"]):r for r in map(json.loads,open("/home/user/vd/runs.jsonl"))}
ok=lambda r:r["status"] in("optimal","infeasible","unbounded")
sec=lambda r:min(r["time"],r["tl"]) if ok(r) else r["tl"]
for th in(4,1):
  for s in("x1","q1","r30"):
    c=dict(解=[0,0,0],下界=[0,0,0]); tot=[0,0]; n=0
    for (a,b,p,v),o in R.items():
      if (a,b,v)!=(s,th,"old") or (a,b,p,"new") not in R: continue
      w=R[a,b,p,"new"]; tot[0]+=sec(o); tot[1]+=sec(w)
      if ok(o) and ok(w): continue
      n+=1
      for k,f,g in(("解","obj",1),("下界","bound",-1)):
        x,y=o.get(f),w.get(f); x=1e99*g if x is None else x; y=1e99*g if y is None else y
        d=(x-y)*g; e=1e-6*max(1,abs(x)) if abs(x)<1e98 else 0; c[k][0 if d>e else 2 if d<-e else 1]+=1
    print(th,s,"解けない",n,"良い/同じ/悪い",c,"合計秒 %.0f → %.0f"%tuple(tot))
  L={}
  for (a,b,p,v),o in R.items():
    if b==th and v=="old" and a in("x1","q1") and (a,b,p,"new") in R: L.setdefault(p,[]).append(math.log((sec(R[a,b,p,"new"])+10)/(sec(o)+10)))
  m={p:sum(x)/len(x) for p,x in L.items()}
  for drop in((),("swath1",),("swath1","neos-911970")):
    v=[x for p,x in m.items() if p not in drop]; rnd=random.Random(0); B=sorted(math.exp(sum(rnd.choices(v,k=len(v)))/len(v)) for _ in range(4000)); print(th,"除く",drop,"%.3f [%.3f, %.3f]"%(math.exp(sum(v)/len(v)),B[100],B[3899]))

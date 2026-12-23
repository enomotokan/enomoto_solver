#!/usr/bin/env python3
"""試作 T の種ごとの表 (秒 / ノード / edge_fix) と「同じ道筋は 1」の比: python3 edgecap_ana.py res_edgecap_Gw2y.jsonl
同じ道筋 = ノード数・状態・目的値・edge_fix がすべて def と同じ組 (1T は決定的なので、秒の差は台の揺れ)。"""
import json,math,collections,sys,random
R={}
for l in open(sys.argv[1]):
    r=json.loads(l); arm=r["tag"].split("_",1)[1]; res=r["result"]
    t=min(res["time"],300) if res["status"] in("optimal","infeasible") else 300
    R[(r["problem"],r["seed"],arm)]=(t,res["nodes"],res["status"],res.get("objective"),r["dyncount"]["edge_fix"],r["dyncount"]["edge_conf"])
probs=sorted({k[0] for k in R})
print("| 問題 | 種 | half 秒/ノード/edge_fix | def | dbl |"); print("|---|---|---|---|---|")
for p in probs:
  for s in (1,2,3):
    c=[R.get((p,s,a)) for a in("half","def","dbl")]
    if not all(c): continue
    print(f"| {p} | {s} | "+" | ".join(f"{x[0]:.1f} / {x[1]} / {x[4]/1e6:.2f}M" for x in c)+" |")
for a in("half","dbl"):
  raw=[];same=[];byp=collections.defaultdict(list)
  for p in probs:
    for s in(1,2,3):
      x=R.get((p,s,a));d=R.get((p,s,"def"))
      if not(x and d):continue
      q=(x[0]+10)/(d[0]+10); raw.append(q)
      sp=x[1]==d[1] and x[2]==d[2] and x[3]==d[3] and x[4]==d[4]
      same.append(1.0 if sp else q); byp[p].append((q,1.0 if sp else q))
  gm=lambda v:math.exp(sum(map(math.log,v))/len(v))
  random.seed(1);bs=[]
  ps=list(byp)
  for _ in range(2000):
    v=[y for p in random.choices(ps,k=len(ps)) for _,y in byp[p]]; bs.append(gm(v))
  bs.sort()
  print(f"{a}/def: そのまま {gm(raw):.3f}, 同じ道筋は1 {gm(same):.3f} [{bs[50]:.3f},{bs[1950]:.3f}] ({len(raw)} 組, 同じ道筋 {sum(1 for r,s in zip(raw,same) if s==1.0)})")

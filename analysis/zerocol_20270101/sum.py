"""P58 のまとめ: python3 sum.py res_p.jsonl。腕 0 と他の腕の比、節点数が同じ組の数、固定・内点法の手間 (時間切れは 300 秒として数える)"""
import json,re,math,sys
R={tuple(r["key"]):r for r in map(json.loads,open(sys.argv[1]))}
ok=lambda r:r["result"].get("status")=="optimal"
T=lambda r:max(r["result"]["time"],.01) if ok(r) else 300
G={}
for (p,t,s,a),r in sorted(R.items()):
    b=R.get((p,t,s,"0"))
    if a=="0" or not b: continue
    z=" ".join(r["z"]); n=sum(int(x)+int(y) for x,y in re.findall(r"fixed (\d+), tightened (\d+)",z)); sec=sum(map(float,re.findall(r"tightened \d+, ([\d.]+)s",z)))
    same=r["result"].get("nodes")==b["result"].get("nodes") and ok(r) and ok(b)
    G.setdefault((t,s),[]).append((T(r)/T(b),(T(r)+1)/(T(b)+1),ok(b),ok(r),same))
    if t=="1" and not same and (ok(r) or ok(b)) or n or sec>.5 or ok(r)!=ok(b): print(p,t,s,"既定",round(T(b),1),b["result"]["nodes"],"→",round(T(r),1),r["result"]["nodes"],"固定・締め",n,"内点法",sec)
g=lambda v:math.exp(sum(map(math.log,v))/len(v)) if v else 1
for k,v in G.items(): print(*k,"n",len(v),"解",sum(x[2] for x in v),"→",sum(x[3] for x in v),"比 %.4f (+1秒 %.4f)"%(g([x[0] for x in v]),g([x[1] for x in v])),"同じ道",sum(x[4] for x in v),"その比 %.4f"%g([x[0] for x in v if x[4]]))

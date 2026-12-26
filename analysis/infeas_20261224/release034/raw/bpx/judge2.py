# judge2.py arms.jsonl 腕...: 全探索で決めた真の値で、誤答・正しく解けた数・両方正しい組の (秒+10) の比 (0.3.3 = vE に対する) を出す
import json,sys,math,random,collections
D=__file__.rsplit("/",1)[0]; B=json.load(open(D+"/bp_true.json")); R=collections.defaultdict(dict)
for l in open(sys.argv[1]): r=json.loads(l); R[r["name"],r["seed"]][r["arm"]]=r
und=sorted({n for n,_ in R if n not in B}); print("真の値がない",und)
R={k:v for k,v in R.items() if k[0] in B}
def ok(n,r): return r["status"]=="optimal" and abs(r["objective"]-B[n])<1e-4
def bad(n,r): return (r["status"]=="optimal" and not ok(n,r)) or (r.get("bound") is not None and r["bound"]>B[n]+1e-4)
for a in ("vE",*sys.argv[2:]):
    K=[k for k in R if a in R[k] and "vE" in R[k]]; W=[k for k in K if bad(k[0],R[k][a])]; G=[k for k in K if ok(k[0],R[k][a]) and ok(k[0],R[k]["vE"])]
    P=sorted({k[0] for k in G}); q={p:[math.log((R[k][a]["time"]+10)/(R[k]["vE"]["time"]+10)) for k in G if k[0]==p] for p in P}; g=random.Random(1)
    m=lambda ps:math.exp(sum(sum(q[p]) for p in ps)/sum(len(q[p]) for p in ps)); b=sorted(m(g.choices(P,k=len(P))) for _ in range(4000))
    print(a,"走",len(K),"誤答",len(W),sorted(collections.Counter(k[0] for k in W).items()),"正しく解けた",sum(ok(k[0],R[k][a]) for k in K),"両方正しい",len(G),"比(+10) %.2f [%.2f, %.2f]"%(m(P),b[100],b[3899]))

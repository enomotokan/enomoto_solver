import glob,json
R={(r["p"],r["arm"]):r for r in map(json.loads,open("/home/user/enomoto_solver/analysis/brrow_20270101/res_k.jsonl"))}
def rd(f):
    o=[]
    for l in open(f):
        t=l.split()
        if t and t[0]=="BRV": o.append([int(t[1]),int(t[2])]+[float(x) for x in t[3:]])
    return o
r=lambda x:min(1,x[3]/x[2]) if x[2]>0 else 1.0
m=lambda L:sum(L)/len(L) if L else float("nan")
print("問題 | K: 数 r(8) r(9-) l 隙間÷列y 中央 | k: 切替節 後の数 r 手間/平均反復 | 秒/節 既定 k 比 | 節 tree")
for f in sorted(glob.glob("*_1ervKL")):
    p=f[:-7];K=rd(f);k=rd(p+"_1ervkL");a=[x for x in k if x[1]==1 and x[0]>0];sh=[x for x in k][:8];post=k[8:]
    b,q=R[p,"base"],R[p,"1ervk"];sb=b["time"]/b["nodes"];sq=q["time"]/q["nodes"];
    L=sorted(x[4]/x[3] for x in K if x[3]>0 and x[4]<1e200) or [float("nan")]
    c=m([x[5]/max(1,x[6]) for x in post]) 
    print(f"{p[:20]:20} {len(K):4} {m([r(x) for x in K[:8]]):.3f} {m([r(x) for x in K[8:]]):.3f} {L[len(L)//2]:8.1f} | {post[0][0] if post else -1:6} {len(post):5} {m([r(x) for x in post]):.3f} {c:6.1f} | {sb*1e3:7.2f} {sq*1e3:7.2f} {sq/sb:.2f} | {b['nodes']} {q['nodes']} {b['status'][:3]}{q['status'][:3]}")

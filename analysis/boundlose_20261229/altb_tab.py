"""ALTROOT B の表: python3 altb_tab.py res.jsonl 既定の腕 腕... 。g = |最適 − 値| / max(1,|最適|) (split.py と同じ)"""
import json,sys,gzip,re
from collections import defaultdict
import split
f,d,*A=sys.argv[1:]; R={}
for l in open(f): r=json.loads(l); R[r["p"],r["q"],r.get("env",{}).get("ENOMOTO_T_MIP_SEED","1"),r["arm"].split("@")[0]]=r
def g(p,v):
    try: v=float(v)
    except (TypeError,ValueError): return None
    return None if v!=v or abs(v)==float("inf") else split.g(p,v)
def log(r): return gzip.open(f"logs/{r['p']}_q{r['q']}_{r['arm']}.log.gz","rt",errors="replace").read()
s=lambda x:"—" if x is None else f"{x:.4f}"
print("| 問題 | 並び・種 | 腕 | 終わり | 下界の g | 縮み | 解の g | ノード | 戻った回・上がった回 | 木 : 根の手間 |\n|---|---|---|---|---|---|---|---|---|---|")
S=defaultdict(list); W=defaultdict(lambda:[0,0])
for (p,q,sd,a),r in sorted(R.items(),key=lambda x:(x[0][:3],[d,*A].index(x[0][3]))):
    b=R.get((p,q,sd,d)); gb,gi=g(p,r["bound"]),g(p,r["objective"]); sh=None; b0=g(p,b["bound"]) if b else None
    if a!=d and b0:
        sh=1-gb/b0; S[a].append(sh); i0=g(p,b["objective"])
        x,y=(9 if gi is None else gi),(9 if i0 is None else i0)
        W[a][0]+=x<y-1e-3; W[a][1]+=x>y+1e-3
    t=log(r) if a!=d else ""
    T=re.findall(r"ALTROOT turn \d+: tree work ([\d.]+) .*?root work ([\d.]+)",t); ra=t.count("raised true")
    print(f"| {p} | q{q}・{sd} | {a} | {r['status']} {r['time']:.0f} | {s(gb)} | {'' if sh is None else f'{100*sh:.0f}%'} | {s(gi)} | {r['nodes']} | {f'{len(T)}・{ra}' if a!=d else ''} | {f'{sum(float(x) for x,_ in T):.0f} : {sum(float(y) for _,y in T):.0f}' if T else ''} |")
for a in A: print(f"\n{a}: 縮みの平均 {100*sum(S[a])/max(1,len(S[a])):.1f}% ({len(S[a])} 組)、解 良い {W[a][0]}・悪い {W[a][1]}")

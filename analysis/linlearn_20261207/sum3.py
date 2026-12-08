"""段 3 の集計: python sum3.py (この目録で) → 表を標準出力に。
def・A は段 1、A_cn は段 2 の計測の行 (同じ res.jsonl)。"""
import json,math
R=[json.loads(l) for l in open("res.jsonl")]
arms=["def","def_d","A","A_cn","A_d","A_de"]
probs=[]
for r in R:
    if r["prob"] not in probs: probs.append(r["prob"])
def get(p,a,T,s):
    r=[x for x in R if x["prob"]==p and x["arm"]==a and x["threads"]==T and x["seed"]==s]
    return r[-1] if r else None
for T in (1,4):
    print(f"\n### {T}T  (秒/ノード、種1|種2)")
    print("| 問題 | "+" | ".join(arms)+" |"); print("|"+"---|"*(len(arms)+1))
    for p in probs:
        cells=[]
        for a in arms:
            xs=[]
            for s in (1,2):
                r=get(p,a,T,s)
                if not r: xs.append("-"); continue
                q=r["result"]; st=q.get("status")
                xs.append(f"{q.get('time',0):.1f}/{q.get('nodes')}"+("" if st=="optimal" else f"({st[:3]})"))
            cells.append(" \\| ".join(xs))
        print(f"| {p} | "+" | ".join(cells)+" |")
    for a in arms:
        ts=[min(get(p,a,T,s)["result"].get("time",300),300) for p in probs for s in (1,2) if get(p,a,T,s)]
        un=sum(1 for p in probs for s in (1,2) if get(p,a,T,s) and get(p,a,T,s)["result"].get("status")!="optimal")
        print(a,"sgm10",round(math.exp(sum(math.log(t+10) for t in ts)/len(ts))-10,2),"n",len(ts),"unsolved",un)
K=["calls","nostep","fail_slack","out","added","declined","clause_like","card","card_k","general","shorter","out_len","clause_len","div","sat","cdiv"]
L=["conflicts","tightened","used_rows","live"]
for T in (1,4):
  print(f"\n### 段 2・3 の数え {T}T (種 1・2 の和)")
  print("| 問題 | 腕 | "+" | ".join(K+L)+" | 線形 ms (分析/伝播) | 節 ms (伝播/分析) |"); print("|"+"---|"*(len(K)+len(L)+4))
  for p in probs:
    for a in ["A_cn","def_d","A_d","A_de"]:
        s=dict.fromkeys(K+L+["us_lin","us_linprop","us_clprop","us_clanal"],0)
        for sd in (1,2):
            r=get(p,a,T,sd)
            if not r: continue
            s2=r["linlearn"].get("s2",{})
            for k in K+["us_lin","us_linprop","us_clprop","us_clanal"]: s[k]+=s2.get(k,0)
            for k in L: s[k]+=r["linlearn"][k]
        if s["calls"]:
            print(f"| {p} | {a} | "+" | ".join(str(s[k]) for k in K+L)+f" | {s['us_lin']//1000}/{s['us_linprop']//1000} | {s['us_clprop']//1000}/{s['us_clanal']//1000} |")

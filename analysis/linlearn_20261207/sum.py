"""res.jsonl の集計: python sum.py (この目録で) → 表を標準出力に。"""
import json,sys,math
R=[json.loads(l) for l in open("res.jsonl")]
arms=["def","def_ll","A","A_ll","A_llo"]
probs=[]
for r in R:
    if r["prob"] not in probs: probs.append(r["prob"])
for T in (1,4):
    print(f"\n### {T}T  (秒/ノード、種1|種2)")
    print("| 問題 | "+" | ".join(arms)+" |"); print("|"+"---|"*(len(arms)+1))
    for p in probs:
        cells=[]
        for a in arms:
            xs=[]
            for s in (1,2):
                r=[x for x in R if x["prob"]==p and x["arm"]==a and x["threads"]==T and x["seed"]==s]
                if not r: xs.append("-"); continue
                q=r[-1]["result"]; st=q.get("status")
                t=q.get("time",0); n=q.get("nodes")
                xs.append(f"{t:.1f}/{n}"+("" if st=="optimal" else f"({st[:3]})"))
            cells.append(" \\| ".join(xs))
        print(f"| {p} | "+" | ".join(cells)+" |")
    # sgm
    for a in arms:
        ts=[min(x["result"].get("time",300),300) for x in R if x["arm"]==a and x["threads"]==T]
        print(a, "sgm10", round(math.exp(sum(math.log(t+10) for t in ts)/len(ts))-10,2), "n",len(ts), "unsolved", sum(1 for x in R if x["arm"]==a and x["threads"]==T and x["result"].get("status")!="optimal"))
print("\n### 学びの数え (種 1・2 の和)")
K=["tried","obj","learned","fallback","start","conflicts","tightened","used_rows","removed","dup","live","engines"]
print("| 問題 | T | 腕 | "+" | ".join(K)+" |"); print("|"+"---|"*(len(K)+3))
for T in (1,4):
  for p in probs:
    for a in ["def_ll","A_ll","A_llo"]:
        s=dict.fromkeys(K,0)
        for x in R:
            if x["prob"]==p and x["arm"]==a and x["threads"]==T:
                for k in K: s[k]+=x["linlearn"][k]
        if s["tried"] or s["engines"]:
            print(f"| {p} | {T} | {a} | "+" | ".join(str(s[k]) for k in K)+" |")

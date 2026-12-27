"""P58 の 1T (60 秒、種 1) で、PACKCNT・PACKALNS の道筋が既定と同じかを見る。python3 tab_p58.py"""
import json, math, statistics as st
P = {(x["tag"], x["problem"]): x["result"] for x in map(json.loads, open("res_p58.jsonl"))}
for t in ("cnt", "alns"):
    same = dif = tl = 0; ra = []; big = []
    for p in dict.fromkeys(j[0] for j in json.load(open("jobs_p58.json"))):
        a, b = P.get(("def", p)), P.get((t, p))
        if not a or not b: print("未", p); continue
        x = (b["time"] + 10) / (a["time"] + 10); ra.append(math.log(x))
        if max(x, 1 / x) > 1.2: big.append((p, round(a["time"], 1), round(b["time"], 1)))
        if a["status"] == b["status"] == "optimal":
            if all(a.get(k) == b.get(k) for k in ("nodes", "objective", "bound")): same += 1
            else: dif += 1; print(t, "違う", p, a, b)
        else: tl += 1; print(t, "時間切れ", p, *(f"{r['status']} {r.get('objective')} n{r.get('nodes')}" for r in (a, b)), sep=" | ")
    m, s = st.mean(ra), 1.96 * st.stdev(ra) / math.sqrt(len(ra))
    print(f"## {t}: {len(ra)} 問 同じ {same} 違う {dif} 時間切れ {tl} 比 {math.exp(m):.3f} ({math.exp(m-s):.3f}〜{math.exp(m+s):.3f}) 解けた {sum(P[('def',p)]['status']=='optimal' for q,p in P if q=='def')}→{sum(r['status']=='optimal' for (q,p),r in P.items() if q==t)} 1.2 倍超 {big}")

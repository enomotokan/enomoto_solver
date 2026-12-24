"""infeas 46 問の試作の集計: python3 ab_inf.py res_inf_t1.jsonl。比は (秒+10) の幾何平均と問題の bootstrap (1 万回) の 95% 区間。crash は抜く"""
import json, math, random, sys
R = {}
for r in map(json.loads, open(sys.argv[1])): R.setdefault(r["problem"], {})[r["tag"]] = r["result"]
R = {p: d for p, d in R.items() if all(x["status"] != "crash" for x in d.values())}
arms = sorted({t for d in R.values() for t in d} - {"inf_def"})
sec = lambda x: min(x["time"], 120.0)
print("問題", "def", *arms, "状態")
for p, d in sorted(R.items(), key=lambda t: -abs(math.log((sec(t[1]["inf_def"]) + 1) / (min(sec(t[1][a]) for a in arms) + 1)))):
    st = {x["status"] for x in d.values()}
    if max(map(sec, d.values())) - min(map(sec, d.values())) > 0.3 or len(st) > 1:
        print(p, *(f"{sec(d[a]):.2f}" for a in ["inf_def"] + arms), "/".join(d[a]["status"] for a in ["inf_def"] + arms) if len(st) > 1 else st.pop())
g = random.Random(1)
for a in arms:
    L = [math.log((sec(d[a]) + 10) / (sec(d["inf_def"]) + 10)) for d in R.values()]
    B = sorted(sum(g.choices(L, k=len(L))) / len(L) for _ in range(10000))
    n = lambda t: sum(d[t]["status"] == "infeasible" for d in R.values())
    print(f"{a}: {len(L)} 問 比 {math.exp(sum(L)/len(L)):.3f} [{math.exp(B[250]):.3f}, {math.exp(B[9749]):.3f}] 実行不能と示した数 def {n('inf_def')} → {n(a)}、合計秒 {sum(sec(d['inf_def']) for d in R.values()):.0f} → {sum(sec(d[a]) for d in R.values()):.0f}")
print("状態", sorted({(a, x["status"]) for d in R.values() for a, x in d.items()}))

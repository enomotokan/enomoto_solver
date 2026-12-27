"""1 問の腕の表: python3 cmp_arms.py 問題 基準の腕[,腕...] res.jsonl [...]。種ごとの秒 (ノード、* は時間切れ) と、共通の種での (秒+10) の幾何平均の比"""
import collections, json, math, sys
R = collections.defaultdict(dict)
for f in sys.argv[3:]:
    for r in map(json.loads, open(f)):
        if r["problem"] != sys.argv[1]: continue
        x = r["result"]; ok = x["status"] == "optimal"; R[r["arm"]][r["seed"]] = (x["time"] if ok else r["tl"], x["nodes"], ok)
B = sys.argv[2].split(","); S = sorted({s for d in R.values() for s in d})
print("| 腕 | " + " | ".join(f"種 {s}" for s in S) + " | " + " | ".join("/" + b for b in B) + " |\n" + "|---" * (len(S) + len(B) + 1) + "|")
for a, d in R.items():
    q = []
    for b in B:
        c = [s for s in d if s in R[b]]; q.append("%.2f" % math.exp(sum(math.log((d[s][0] + 10) / (R[b][s][0] + 10)) for s in c) / len(c)) if c else "—")
    print(f"| {a} | " + " | ".join("%.0f%s (%d)" % (d[s][0], "" if d[s][2] else "*", d[s][1]) if s in d else "—" for s in S) + " | " + " | ".join(q) + " |")

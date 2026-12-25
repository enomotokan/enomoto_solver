"""種 1 で SUBFIX の潜りが動いた問題を、固定した列の数の多い順に s250r10・co-100 のほか 3 問まで選び、種 2・3 の作業表 jobs_v2.json を作る"""
import gzip, json, re
J = json.load(open("jobs_v1.json")); D = {}
for p in dict.fromkeys(j[0] for j in J):
    t = gzip.open(f"logs/v21_{p}_s1.log.gz", "rt").read(); D[p] = max([int(x) for x in re.findall(r"SUBFIX \S+ try.*?depth (\d+)", t)], default=0)
print(D); Q = ["s250r10", "co-100"] + [p for p in sorted(D, key=D.get, reverse=True) if D[p] and p not in ("s250r10", "co-100")][:3]; print(Q)
E = {(j[0], j[3]): j for j in J}
json.dump([[p, s, 120, t, E[p, t][4]] for s in (2, 3) for i, p in enumerate(Q) for t in (("v20", "v21") if (i + s) % 2 else ("v21", "v20"))], open("jobs_v2.json", "w"))

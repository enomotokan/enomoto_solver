"""束の害の確かめと切り分け (next.md 5.2.5): python3 harm_ana.py [結果]。問題・腕ごとの手間の比 (時間切れは上限までの手間)、重い種の数、時間切れの数。"""
import gzip, json, math, re, sys
R = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else "res_k_harm.jsonl"):
    r = json.loads(l); R[r["problem"], r["seed"], r["tag"]] = r["result"]
def tk(p, s, t):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"../removeC_20261224/logs/{t}_{p}_s{s}.log.gz", "rt", errors="replace").read(), re.M); return int(m[-1]) * 1e-9 if m else None
for p in dict.fromkeys(k[0] for k in R):
    for t in dict.fromkeys(k[2] for k in R):
        S = [s for q, s, u in R if q == p and u == t]; q = {s: tk(p, s, t) / tk(p, s, "k0") for s in S if (p, s, "k0") in R}
        if q: print("%-20s %-8s 比 %.3f 重い種 %d/%d 時間切れ %d 値 %s |" % (p, t, math.exp(sum(map(math.log, q.values())) / len(q)), sum(v > 1 for v in q.values()), len(q), sum(R[p, s, t]["status"] != "optimal" for s in S), sorted({"%.6g" % R[p, s, t]["objective"] for s in S if R[p, s, t].get("objective") is not None})), " ".join("%.2f" % q[s] for s in sorted(q)), "| 秒", " ".join("%.0f" % R[p, s, t]["time"] for s in sorted(q)))

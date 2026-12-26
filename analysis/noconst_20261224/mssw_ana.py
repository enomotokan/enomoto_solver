"""mas74・swath1 の 4T の秒の比 (13 個 / 既定だけ): python3 mssw_ana.py。種 1・2 (res_r13_t4_s*.jsonl) と、新しい種 3〜10 (res_mssw_t4.jsonl)。(秒 + 10) の比、区間は種で引き直す bootstrap 95%。"""
import json, math, random
R = {}
for f in ("res_r13_t4_s1.jsonl", "res_r13_t4_s2.jsonl", "res_mssw_t4.jsonl"):
    for r in map(json.loads, open(f)): R[r["problem"], r["seed"], "n" if r["tag"] in ("newt4", "r13st4") else "o"] = r["result"]
def t(x): return x["time"] if x["status"] == "optimal" else 300.
for p in ("mas74", "swath1"):
    d = {}
    for s in range(1, 11):
        a, b = R[p, s, "o"], R[p, s, "n"]; d[s] = math.log((t(b) + 10) / (t(a) + 10))
        print("%s 種 %d %.1f → %.1f 秒 (%.2f) ノード %d → %d %s" % (p, s, t(a), t(b), math.exp(d[s]), a["nodes"], b["nodes"], "" if a["status"] == b["status"] == "optimal" else (a["status"], b["status"])))
    for n, g in (("種 3〜10", range(3, 11)), ("種 1〜10", range(1, 11))):
        v = [d[s] for s in g]; q = random.Random(1); b = sorted(sum(q.choices(v, k=len(v))) / len(v) for _ in range(4000)); print("==", p, n, "%.3f [%.3f, %.3f]" % tuple(math.exp(x) for x in (sum(v) / len(v), b[100], b[3899])), "遅い種", sum(x > 0 for x in v), "/", len(v))

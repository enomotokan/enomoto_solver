"""時間切れの境目の問題の比べ (next.md 6 節): python3 tl_ana.py 結果 [札の終わり]。問題・種ごとに 秒 (時間切れは TL)・手間の比・下界・解。"""
import gzip, json, math, re, sys
R = {}; x = sys.argv[2] if len(sys.argv) > 2 else ""
for l in open(sys.argv[1]): r = json.loads(l); R[r["problem"], r["seed"], r["tag"]] = r
def tk(p, s, t):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"../removeC_20261224/logs/{t}_{p}_s{s}.log.gz", "rt", errors="replace").read(), re.M); return int(m[-1]) * 1e-9 if m else None
T = ["n0" + x, "nA" + x, "nB" + x]; q = {t: [] for t in T[1:]}
for p, s in dict.fromkeys(k[:2] for k in R):
    b = tk(p, s, T[0]); print(p, "種", s)
    for t in T:
        if (p, s, t) not in R: continue
        r = R[p, s, t]; o = r["result"]; k = tk(p, s, t); ok = o["status"] == "optimal"
        print("   %-4s %-6s %6.0f 秒 手間 %7.1f 比 %.2f ノード %s 下界 %.8g 解 %s RSS %d" % (t, "解けた" if ok else o["status"], o["time"], k or 0, (o["time"] / R[p, s, T[0]]["result"]["time"]) if x else k / b, o.get("nodes"), o.get("bound") or 0, o.get("objective"), (r["rss_kb"] or 0) // 1024))
        if t != T[0]: q[t].append(math.log((o["time"] + 10) / (R[p, s, T[0]]["result"]["time"] + 10) if x else (k + 10) / (b + 10)))
for t, v in q.items():
    if v: print(t, "比 (+10) %.3f (%d 組)、解けた %d / 既定 %d" % (math.exp(sum(v) / len(v)), len(v), sum(R[k]["result"]["status"] == "optimal" for k in R if k[2] == t), sum(R[k]["result"]["status"] == "optimal" for k in R if k[2] == T[0])))

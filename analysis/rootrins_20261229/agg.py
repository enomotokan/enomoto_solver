"""res_p58_t<T>_{x1,q}.jsonl (複数なら , で区切る) の集計: 並び (元・q1・q2) ごとと全体で、両腕のそろった問題の (秒+10) の幾何平均の比 (nfig / 既定)、解けた数、道筋 (状態・ノード数) の違い。
python3 agg.py res.jsonl [秒の上限]"""
import json, math, sys
from collections import defaultdict
R = defaultdict(dict)
for r in (json.loads(l) for f in sys.argv[1].split(",") for l in open(f)):
    R[r["problem"]][r["tag"].split("_t")[0]] = r
tl = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
def sec(r): x = r["result"]; return min(tl, x.get("time") or tl) if x.get("status") == "optimal" else tl
G = defaultdict(list)
for p, v in R.items():
    if "def" in v and "nfig" in v: G[p.rsplit("_", 1)[1] if p.endswith(("_q1", "_q2")) else "元"].append(p)
for g in ["元", "q1", "q2", "全部"]:
    P = sum(G.values(), []) if g == "全部" else G[g]
    if not P: continue
    lr = [math.log((sec(R[p]["nfig"]) + 10) / (sec(R[p]["def"]) + 10)) for p in P]
    m = sum(lr) / len(lr); sd = (sum((x - m) ** 2 for x in lr) / max(1, len(lr) - 1)) ** 0.5; h = 1.96 * sd / len(lr) ** 0.5
    sol = [sum(R[p][a]["result"].get("status") == "optimal" for p in P) for a in ("def", "nfig")]
    same = sum(R[p]["def"]["result"].get("nodes") == R[p]["nfig"]["result"].get("nodes") and R[p]["def"]["result"].get("status") == R[p]["nfig"]["result"].get("status") for p in P)
    print(f"{g}: {len(P)} 問、(秒+10) の比 {math.exp(m):.3f} (95% {math.exp(m-h):.3f}〜{math.exp(m+h):.3f})、解けた 既定 {sol[0]} → nfig {sol[1]}、ノード数と状態が同じ {same}")
print("秒の差が 20% 以上 (秒+10 で) の問題:")
for p in sorted(sum(G.values(), [])):
    d, a = sec(R[p]["def"]), sec(R[p]["nfig"])
    if abs(math.log((a + 10) / (d + 10))) > math.log(1.2):
        print(f"  {p}: 既定 {d:.1f} s ({R[p]['def']['result'].get('status')}) → nfig {a:.1f} s ({R[p]['nfig']['result'].get('status')})")

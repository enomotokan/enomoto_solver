"""python3 dsum.py: D の時間の比 (b = GSHARE=f ÷ a = 既定、+1 秒、60 秒で打ち切り) と、問題を単位にした再抽出の 95% 区間"""
import json, math, random, collections
from pathlib import Path
D = Path(__file__).resolve().parent; R = {(r["s"], r["p"], r["arm"]): r for r in map(json.loads, open(D / "dres.jsonl"))}
t = lambda r: min(60.0, r["time"]) if r["status"] in ("optimal", "infeasible") else 60.0
L = collections.defaultdict(list); N = collections.defaultdict(list); W = []
for (s, p, arm), b in R.items():
    if arm != "b": continue
    a = R[s, p, "a"]; x = math.log((t(b) + 1) / (t(a) + 1)); (L if b["g"] else N)[s].append((p, x)); 
    if b["g"]: W.append((s, p, a["status"], round(t(a), 1), b["status"], round(t(b), 1), round(math.exp(x), 2), a["restarts"], b["restarts"], sum(g[1] for g in b["g"]), sum(g[3] for g in b["g"]), sum(g[4] for g in b["g"])))
def ci(v):
    by = collections.defaultdict(list); [by[p].append(x) for p, x in v]; ks = list(by); rng = random.Random(1); z = []
    for _ in range(10000):
        q = [x for k in rng.choices(ks, k=len(ks)) for x in by[k]]; z.append(sum(q) / len(q))
    z.sort(); return tuple(round(math.exp(z[int(f * len(z))]), 3) for f in (0.025, 0.975))
for n, v in [(s, L[s]) for s in ("x1", "q1", "q2")] + [("3 つまとめ", sum((L[s] for s in ("x1", "q1", "q2")), []))]:
    print(n, "受け取りあり", len(v), "比", round(math.exp(sum(x for _, x in v) / len(v)), 3), "95%", ci(v))
for n, v in [(s, L[s] + N[s]) for s in ("x1", "q1", "q2")] + [("3 つまとめ", sum((L[s] + N[s] for s in ("x1", "q1", "q2")), []))]:
    print(n, "測ったすべての組", len(v), "比", round(math.exp(sum(x for _, x in v) / len(v)), 3), "95%", ci(v), "中央値", round(math.exp(sorted(x for _, x in v)[len(v) // 2]), 3))
nb = sum(not R[s, p, "b"]["restarts"] and not R[s, p, "a"]["restarts"] for s in N for p, _ in N[s]); print("受け取りなしの組のうち両腕とも再スタートなし", nb)
v = sum(N.values(), []); print("受け取りなしの組 (揺れの目安)", len(v), "比", round(math.exp(sum(x for _, x in v) / len(v)), 3), ci(v))
print("| 並び | 問題 | 既定 | 秒 | f | 秒 | 比 | 再スタート 既定/f | 狭めた列 | FJ の改善 | 暫定解 |\n|---|---|---|---|---|---|---|---|---|---|---|")
for w in W: print("| " + " | ".join(map(str, w[:7])) + f" | {w[7]}/{w[8]} | " + " | ".join(map(str, w[9:])) + " |")
bad = [(k, r["status"], r.get("objective")) for k, r in R.items() if r["status"] not in ("optimal", "infeasible", "time_limit")]; print("落ち", bad)
for s, p in {(k[0], k[1]) for k in R}:
    a, b = R[s, p, "a"], R[s, p, "b"]
    if a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 2e-4 * max(1, abs(a["objective"])): print("目的値の違い", s, p, a["objective"], b["objective"])

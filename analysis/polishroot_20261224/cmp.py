"""既定 / a の直列の比べ (res_cmp.jsonl) のまとめ。秒の比は (a + 1) / (既定 + 1) のずらし幾何平均、時間切れは 120 秒。
変わる問題は実測、残りの問題 (58 問中) は 1 と置いて 58 問の比に直す。信頼区間は問題ごとの種の平均の再抽出"""
import json, math, random
from collections import defaultdict
R = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open("res_cmp.jsonl"))}
un = "drayage-25-23 exp-1-500-5-5 mik-250-20-75-4 neos-827175 p200x1188c physiciansched6-2 10teams 30n20b8 air03 graph20-20-1rand".split()
T = lambda r: min(r["time"], 120.0) if r["status"] == "optimal" else 120.0
Q = defaultdict(dict); so = [0, 0]; bad = []
for (p, s, t), d in sorted(R.items()):
    if t != "cmp_def" or (p, s, "cmp_a") not in R: continue
    a = R[p, s, "cmp_a"]; Q[p][s] = math.log((T(a) + 1) / (T(d) + 1)); so[0] += d["status"] == "optimal"; so[1] += a["status"] == "optimal"
    if d["status"] == a["status"] == "optimal" and abs(d["objective"] - a["objective"]) > 1e-6 * max(1, abs(d["objective"])): bad.append((p, s, d["objective"], a["objective"]))
    if p not in un: print(f"{p:18s} s{s} {d['status'][:7]} {T(d):6.1f} {d['nodes']:7d} {d['objective']} -> {a['status'][:7]} {T(a):6.1f} {a['nodes']:7d} {a['objective']}  比 {math.exp(Q[p][s]):.3f}")
gm = lambda v: math.exp(sum(v) / len(v)); mean = lambda q: sum(q.values()) / len(q)
C = [mean(Q[p]) for p in Q if p not in un]; U = [mean(Q[p]) for p in Q if p in un]; full = C + [0.0] * (58 - len(C)); g = random.Random(1)
B = sorted(gm([g.choice(full) for _ in full]) for _ in range(10000))
if U: print("変わらない問題", len(U), f"{gm(U):.4f}")
print("変わる問題", len(C), f"{gm(C):.4f}", "種ごと", {s: round(gm([Q[p][s] for p in Q if p not in un and s in Q[p]]), 4) for s in (1, 2, 3) if any(s in Q[p] for p in Q if p not in un)})
print(f"58 問に直した比 {gm(full):.4f} [{B[250]:.4f}, {B[9750]:.4f}]", "解けた (既定, a)", so, "最適値の食い違い", bad)

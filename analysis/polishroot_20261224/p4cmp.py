"""4T の既定 / p (res_p4cmp.jsonl) のまとめ: 秒の比は (p + 1) / (既定 + 1)。p が実際に働いた組と、働かなかった組 (揺れだけ) を分けて出す。58 問の比は働いた問題以外を 1 と置く"""
import gzip, json, math, random, sys
# python p4cmp.py [結果 札の頭 スレッド] (既定は res_p4cmp.jsonl b4 4)
F0, TG, TH = (sys.argv[1:] + ["res_p4cmp.jsonl", "b4", "4"][len(sys.argv) - 1:])
from collections import defaultdict
D = defaultdict(dict)
for r in map(json.loads, open(F0)): D[r["problem"], r["seed"]][r["tag"].split("_")[1]] = r["result"]
T = lambda r: min(r["time"], 120.0) if r["status"] == "optimal" else 120.0
G = {True: defaultdict(list), False: defaultdict(list)}; so = [0, 0]; bad = 0
for (p, s), d in sorted(D.items()):
    f = gzip.open(f"logs/{TG}_p_{p}_t{TH}_s{s}.log.gz", "rt", errors="replace").read().count("POLISH_ROOT p: pres"); a, b = d["def"], d["p"]
    q = math.log((T(b) + 1) / (T(a) + 1)); G[f > 0][p].append(q); so[0] += a["status"] == "optimal"; so[1] += b["status"] == "optimal"
    bad += a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-6 * max(1, abs(a["objective"]))
    print(f"{p:16s} s{s} 働いた {f} 本  {a['status'][:7]} {T(a):6.1f} {a['nodes']:7d} {a['objective']} -> {b['status'][:7]} {T(b):6.1f} {b['nodes']:7d} {b['objective']}  比 {math.exp(q):.3f}")
g = random.Random(1); gm = lambda v: math.exp(sum(v) / len(v))
for k in (True, False):
    if not G[k]: continue
    C = [sum(v) / len(v) for v in G[k].values()]; F = C + [0.0] * (58 - len(C)); B = sorted(gm([g.choice(F) for _ in F]) for _ in range(10000))
    print("働いた組" if k else "働かなかった組 (揺れ)", sum(map(len, G[k].values())), "組", len(C), f"問 比 {gm(C):.4f}  58 問に直した比 {gm(F):.4f} [{B[250]:.4f}, {B[9750]:.4f}]")
print("解けた (既定, p)", so, "最適値の食い違い", bad)

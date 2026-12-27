"""P58 の診断: 問題ごとの、試し 1 回が解になる割合・暫定解を良くする割合・ミリ秒 (Now / Race / Rand)"""
import gzip, json
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; A = defaultdict(lambda: [0, 0, 0, 0.0, 0, 0, 0])
for f in sorted((D / "logs").glob("g58_k20_*.log.gz")):
    p = f.name[8:].split("_s1")[0]
    for l in gzip.open(f, "rt"):
        if l.startswith("RRPERM {"):
            r = json.loads(l[7:].replace("inf", "Infinity")); a = A[p, r["kind"]]
            a[0] += r["n"]; a[1] += r["hit"]; a[2] += r["better"]; a[3] += r["n"] * r["ms"]; a[4] += 1; a[5] += r["better"] > 0; a[6] += r["fix_best"] > r["fix_now"] and r["better"] > 0
K = ["Now", "Race", "Rand"]; ps = sorted({p for p, _ in A})
print("| 問題 | ラウンド | " + " | ".join(f"{k} 解・良・良いラウンド・固定が増えるラウンド・ms" for k in K) + " |\n|" + "---|" * 5)
for p in ps: print(f"| {p} | {A[p,'Now'][4]} | " + " | ".join(f"{a[1]/a[0]:.2f}・{a[2]/a[0]:.2f}・{a[5]}・{a[6]}・{a[3]/a[0]:.1f}" for a in (A[p, k] for k in K)) + " |")
for k in K: print(k, "良い解の出た問題", sum(A[p, k][2] > 0 for p in ps), "固定が増える問題", sum(A[p, k][6] > 0 for p in ps), "ラウンド", sum(A[p, k][5] for p in ps), "/", sum(A[p, k][4] for p in ps))

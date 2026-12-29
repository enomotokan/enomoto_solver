"""両方の並びをまとめた数 (1e-4、定義をそろえた値): python both.py  (先に imgdata.py で img_runs.csv を作る)
比は問題ごとに 2 つの並びの log の比を平均してから 240 問で平均する。並びによる違いは、並べ替えの比 / 元の並びの比。"""
import csv, math
from pathlib import Path
R = {(int(r["threads"]), r["order"], r["solver"], r["problem"]): (float(r["sec"]), int(r["solved"])) for r in csv.DictReader(open(Path(__file__).resolve().parent / "img_runs.csv")) if float(r["gap"]) == 1e-4}
P = sorted({k[3] for k in R}); Q = ("orig", "perm")
def ci(v):
    n = len(v); m = sum(v) / n; s = (sum((x - m) ** 2 for x in v) / (n - 1) / n) ** .5; return f"{math.exp(m):.3f} [{math.exp(m - 1.96 * s):.3f}, {math.exp(m + 1.96 * s):.3f}]"
for t in (4, 1):
    d = {(q, p): math.log((R[t, q, "ours", p][0] + 10) / (R[t, q, "highs", p][0] + 10)) for q in Q for p in P}; S = {(q, w): {p for p in P if R[t, q, w, p][1]} for q in Q for w in ("ours", "highs")}
    print(f"{t}T 平均 {ci([(d['orig', p] + d['perm', p]) / 2 for p in P])} / 並びによる違い {ci([d['perm', p] - d['orig', p] for p in P])} / 両並びで解けた E {len(S['orig', 'ours'] & S['perm', 'ours'])} H {len(S['orig', 'highs'] & S['perm', 'highs'])}")
    for a, b, n in (("ours", "highs", "E"), ("highs", "ours", "H")): x = sorted((S["orig", a] - S["orig", b]) & (S["perm", a] - S["perm", b])); print(f"  両並びとも {n} だけ {len(x)}: {', '.join(x)}")

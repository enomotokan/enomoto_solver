"""サブ MIP に使った手間の割合 (4T): python3 share.py res.jsonl ログの置き場
ログの行 (sub-MIP: ... TICKS cpu) から、1 走ごとの本数・サブ MIP の手間の和 (秒相当)・それを 秒 × スレッド数 で割った割合・1 本の手間を、腕ごとに平均する。"""
import gzip, json, sys
from collections import defaultdict
from ceil_ana import X
D = defaultdict(list)
for r in map(json.loads, open(sys.argv[1])):
    n = c = 0
    for l in gzip.open(f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}_t{r['threads']}.log.gz", "rt", errors="replace"):
        if m := X.match(l): n += 1; c += float(m[8])
    t = r["result"]["time"]; D[r["problem"], r["tag"].rstrip("0123456789")].append((n / t, c / t / r["threads"], c / max(n, 1), r["result"]["nodes"] / t, r["result"]["nodes"]))
print("| 問題 | 本数/秒 切・入 | 手間の割合 切・入 | 1 本の手間 (秒) 切・入 | ノード/秒 切・入 | ノード数 切・入 |\n|---|---|---|---|---|---|")
for p in dict.fromkeys(k[0] for k in D):
    m = [[sum(x[i] for x in D[p, t]) / len(D[p, t]) for i in range(5)] for t in ("off", "on")]
    print(f"| {p} | " + " | ".join(f"{m[0][i]:{f}}・{m[1][i]:{f}}" for i, f in enumerate((".2f", ".2%", ".3f", ".0f", ".0f"))) + " |")

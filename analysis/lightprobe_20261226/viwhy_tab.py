#!/usr/bin/env python3
"""viwhy_pre.jsonl: 前処理の終わりの大きさ・プロービングの成果が腕で違う問題だけを出す"""
import json
from collections import defaultdict
from pathlib import Path
D = defaultdict(dict)
for l in open(Path(__file__).with_name("viwhy_pre.jsonl")): d = json.loads(l); D[d["p"]][d["arm"]] = d
A = ("0", "k", "kp", "kpg"); same = 0; miss = []; n = 0
print("問題 | 自由な列 0/k/kp/kpg | うち 0-1 | プロービングの固定の合計 | 締めの合計 | 行・非零 0→kp→kpg | 秒 | プロービングの手間 (0 を 1 として)")
for p, q in D.items():
    if any(a not in q or q[a].get("free") is None for a in A): miss.append(p); continue
    n += 1; key = lambda d: (d["free"], d["bin"], tuple(d["H"][:4:1][1:4]) if 0 else tuple(d["H"][1:4]), sum(x[2] for x in d["probe"]), sum(x[3] for x in d["probe"]))
    if len({key(q[a])[:3] for a in A}) == 1 and len({key(q[a]) for a in A}) == 1: same += 1; continue
    g = lambda f: "/".join(str(f(q[a])) for a in A); b = max(1, q["0"]["ptick"])
    print(p, "|", g(lambda d: d["free"]), "|", g(lambda d: d["bin"]), "|", g(lambda d: sum(x[2] for x in d["probe"])), "|", g(lambda d: sum(x[3] for x in d["probe"])), "|", " → ".join("・".join((q[a]["H"][1], q[a]["H"][3])) for a in ("0", "kp", "kpg")), "|", g(lambda d: d["secs"]), "|", g(lambda d: round(d["ptick"] / b, 2)))
print("比べた問題", n, "まったく同じ", same, "書き出しなし", miss)
import math
for a in A[1:]:
    v = [float(q[a]["secs"]) + .1 for q in D.values() if all(x in q and q[x].get("free") is not None and q[x]["secs"] for x in A)]; w = [float(q["0"]["secs"]) + .1 for q in D.values() if all(x in q and q[x].get("free") is not None and q[x]["secs"] for x in A)]; print(a, "前処理の秒の幾何平均の比 (3 並列での目安)", round(math.exp(sum(math.log(x / y) for x, y in zip(v, w)) / len(v)), 3))

"""腕ごとの秒とノードを (問題, 並び) で並べる: python sum_arms.py [問題,...]"""
import json, sys
from collections import defaultdict
P = sys.argv[1].split(",") if len(sys.argv) > 1 else None; T = defaultdict(dict); A = []
for r in map(json.loads, open("res.jsonl")):
    if r["th"] != 1 or r["status"] == "crash" or (P and r["p"] not in P): continue
    a = r["who"]; A.append(a) if a not in A else None; T[r["p"], r["q"], "既定の並べ直し" if r.get("ro") or r["p"] in ("neos-1122047", "n2seq36q") else ""][a] = f'{">" if r["status"] == "time_limit" else ""}{r["time"]:.1f} ({r["nodes"]})'
print("| 問題 | 並び | " + " | ".join(A) + " |\n|" + "---|" * (len(A) + 2))
for k in sorted(T): print(f"| {k[0]} | q{k[1]} | " + " | ".join(T[k].get(a, "") for a in A) + " |")

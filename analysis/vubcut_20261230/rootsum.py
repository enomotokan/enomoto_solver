"""根の表: python rootsum.py root.jsonl → 腕ごとの根の終わりの閉じた差と、既定に対する手間の比"""
import json, sys
from base import cl
X = {}; [X.__setitem__((d["p"], d["a"]), d) for f in sys.argv[1:] for d in map(json.loads, open(f))]; A = list(dict.fromkeys(k[1] for k in X)); A.sort(key=lambda a: (a != "-", a))
print("| 問題 | " + " | ".join(A) + " |\n" + "|---" * (len(A) + 1) + "|")
for p in dict.fromkeys(k[0] for k in X):
    o = []; b = X.get((p, "-"), {})
    for a in A:
        d = X.get((p, a), {}); c = cl(p, d.get("bound"))
        o.append((f"{c:.4f}" if c is not None else str(d.get("bound") or d.get("status"))) + (f" ({d['tk'] / b['tk']:.2f})" if a != "-" and d.get("tk") and b.get("tk") else "") + ("*" if d.get("status") == "optimal" else ""))
    print(f"| {p} | " + " | ".join(o) + " |")

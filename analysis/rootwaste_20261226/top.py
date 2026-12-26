"""out/<問題>_1t.json を段ごと・関数ごとに数える。python3 top.py 問題 [上位の数]"""
import collections, json, sys
d = json.load(open(f"out/{sys.argv[1]}_1t.json")); N = int(sys.argv[2]) if len(sys.argv) > 2 else 25
tot = d["total"]; r = d["result"] or {}
print(sys.argv[1], r.get("status"), "nodes", r.get("nodes"), "t", round(r.get("time", 0), 1), "標本", tot)
sec = collections.Counter(); fn = collections.Counter(); sub = 0
for k, s, sb, f, g, n in d["rows"]:
    sec[s] += n; fn[(k, f, g)] += n; sub += n if sb else 0
print("段:", {s: f"{100*n/tot:.1f}%" for s, n in sec.most_common()}, f"サブ MIP {100*sub/tot:.1f}%")
for (k, f, g), n in fn.most_common(N): print(f"{100*n/tot:5.1f}% {k:5} {f:45} {g}")

"""関数 F を含む鎖の、F から外の呼び元 (3 つまで) を数える。python3 under.py 問題 F [上位] [深さ]"""
import collections, json, sys
d = json.load(open(f"/home/user/perf_w2/{sys.argv[1]}_chains.json")); F = sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 8; K = int(sys.argv[4]) if len(sys.argv) > 4 else 7
c = collections.Counter(); T = d["total"]; h = 0
for fs, n in d["chains"]:
    i = max((k for k, f in enumerate(fs) if F in f[1]), default=None)
    if i is None: continue
    h += n; c[" < ".join(f[0].split("/")[-1] + (":" + f[2] if len(f) > 2 else "") + ":" + f[1][-38:] for f in fs[i:i + K])] += n
print(sys.argv[1], F, f"{100*h/T:.1f}%")
for k, n in c.most_common(N): print(f"  {100*n/T:5.1f}% {k}")

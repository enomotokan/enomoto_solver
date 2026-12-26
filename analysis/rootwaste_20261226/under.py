"""out/<問題>_chains.json で、鎖に関数 F を含む標本を、F のすぐ内側の src/ の関数 (深さ D 段) で数える。python3 under.py 問題 F [D] [上位]"""
import collections, json, sys
d = json.load(open(f"out/{sys.argv[1]}_chains.json")); F = sys.argv[2]; D = int(sys.argv[3]) if len(sys.argv) > 3 else 1; N = int(sys.argv[4]) if len(sys.argv) > 4 else 15
tot = d["total"]; c = collections.Counter(); sub = 0
for fs, n in d["chains"]:
    i = next((i for i in range(len(fs) - 1, -1, -1) if F in fs[i][1]), None)
    if i is None: continue
    sub += n
    inner = [f"{a.split('/')[-1]}:{b[:55]}" for a, b in reversed(fs[max(0, i - D):i])]
    c[tuple(inner) or ("(自身)",)] += n
print(f"{sys.argv[1]}: {F} を含む {100*sub/tot:.1f}%")
for k, n in c.most_common(N): print(f"{100*n/tot:5.1f}% {' -> '.join(k)}")

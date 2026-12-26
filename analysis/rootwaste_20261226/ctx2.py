"""out/<問題>_chains.json で、一番内側の src/mip/ の関数が FILE (既定 domain.rs) の標本を、その外の FILE 以外の src/mip/ の関数 (2 段) で数える。
python3 ctx2.py 問題 [FILE] [上位]"""
import collections, json, sys
d = json.load(open(f"out/{sys.argv[1]}_chains.json")); F = sys.argv[2] if len(sys.argv) > 2 else "src/mip/domain.rs"; N = int(sys.argv[3]) if len(sys.argv) > 3 else 15
tot = d["total"]; c = collections.Counter(); sub = 0
for fs, n in d["chains"]:
    m = [f for f in fs if f[0].startswith("src/mip/") and not f[0].startswith(("src/mip/lp_api.rs", "src/mip/lp.rs"))]
    if not m or m[0][0] != F: continue
    o = [f for f in m if f[0] != F]
    c[tuple(f"{a.split('/')[-1]}:{b[:50]}" for a, b in o[:2])] += n; sub += n
print(f"{sys.argv[1]}: {F} {100*sub/tot:.1f}%")
for k, n in c.most_common(N): print(f"{100*n/tot:5.1f}% {' <- '.join(k)}")

"""20 問を並べた表。python3 wide.py <結果.jsonl> [nc|nc4] : 段ごとの割合 (結果なしの割合)"""
import re, subprocess, sys
o = subprocess.run([sys.executable, "parts.py", *sys.argv[1:3]], capture_output=True, text=True).stdout
cur = None; T = {}; H = {}
for l in o.splitlines():
    m = re.match(r"## (\S+) 種 (\d+) \S+: (.*)", l)
    if m: cur = (m[1], m[2]); H[cur] = m[3]; T[cur] = {}; continue
    m = re.match(r"  (.+?)\s+([\d.]+) s\s+([\d.]+)%\s+([\d.]+) µs/節\s+あり\s+([\d.]+)% なし\s+([\d.]+)%", l)
    if m and cur: T[cur][m[1].strip()] = (float(m[3]), float(m[6]), float(m[4]))
ks = {}
for d in T.values():
    for k, v in d.items(): ks.setdefault(k, []).append(v)
n = len(T)
print("段 | 平均% | うち結果なし% | 最大% (問題) | 結果なしの最大% (問題)")
for k in sorted(ks, key=lambda k: -sum(v[0] for v in ks[k])):
    a = max(T, key=lambda c: T[c].get(k, (0, 0))[0]); b = max(T, key=lambda c: T[c].get(k, (0, 0))[1])
    print(f"{k} | {sum(v[0] for v in ks[k])/n:.1f} | {sum(v[1] for v in ks[k])/n:.1f} | {T[a].get(k,(0,0))[0]:.1f} ({a[0]}) | {T[b].get(k,(0,0))[1]:.1f} ({b[0]})")
for c in T:
    top = sorted(T[c].items(), key=lambda x: -x[1][0])[:6]; w = sorted(T[c].items(), key=lambda x: -x[1][1])[:3]
    print(c[0], c[1], H[c]); print("    ", ", ".join(f"{k} {v[0]:.0f}%" for k, v in top), " || なし:", ", ".join(f"{k} {v[1]:.0f}%" for k, v in w), f"計 {sum(v[1] for v in T[c].values()):.0f}%")

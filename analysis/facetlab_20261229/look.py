"""1 問の、外に出た 1 行 + 緩めの塊を見る: python3 look.py 置き場 問題 個数"""
import sys
from blk import *
s = Inst(sys.argv[1], sys.argv[2]); N = int(sys.argv[3]); n = 0
for i, (c, v) in enumerate(s.R):
    if (len(sys.argv) > 4 and s.kind[i] != sys.argv[4]) or s.kind[i] in ("one", "vub", "clq") or not s.fr[c].any(): continue
    b = Block(s, [i], True); r = b.dist(tl=3.0) if 0 < b.k <= 60 else ("skip",)
    if r[0] != "out" or r[1] < 1e-3: continue
    n += 1
    if n > N: break
    c0, v0, l, u = b.L[0]; print(f"行 {i} {s.kind[i]} 長さ {len(c)} 係数の種類 {len(set(abs(v)))} | 面の上: {l:g} <= " + " ".join(f"{q:+g}*{'xyc'[0 if s.bin[j] else 1 if s.isint[j] else 2]}{j}({s.x[j]:.3f})" for j, q in zip(c0, v0)) + f" <= {u:g}")
    print("   緩め:", "; ".join((f"{l:g}<=" if l > -INF else "") + "".join(f"{q:+g}x{j}" for j, q in zip(c, v)) + (f"<={u:g}" if u < INF else "") for c, v, l, u in b.L[1:7]), f"(全 {b.aux})")
    m = max(abs(r[2])); print("   面:", " ".join(f"{q / m:+.4g}*{j}" for j, q in zip(b.J, r[2]) if abs(q) > 1e-9), f"<= {r[3] / m:.5g}  距離 {r[1]:.3g}")

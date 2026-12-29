"""つり合いの矛盾カットを元の行と並べて見る: python3 showbal.py 置き場 balc.so 問題 個数"""
import sys
from balloop import *
s = Inst(sys.argv[1], sys.argv[3]); L, st = sep(C.CDLL(sys.argv[2]), s, s.x, 0, 20); print(len(L), "本", st[:5]); f = lambda c, v: " ".join(f"{q:+g}{'xyc'[0 if s.bin[j] else 1 if s.isint[j] else 2]}{j}({s.x[j]:.3f}/{s.ub[j]:g})" for j, q in zip(c, v))
for c, v, u, i in L[:int(sys.argv[4])]:
    print(f"行 {i}: {s.rl[i]:g} <= {f(*s.R[i])[:420]} <= {s.ru[i]:g}\n   カット: {f(c, v)[:420]} <= {u:g}  破れ {v @ s.x[c] - u:.3g}")
    for j in c[v > 0][:1]:
        for r in range(len(s.R)):
            if j in s.R[r][0] and r != i and len(s.R[r][0]) < 40: print("     行", r, s.rl[r], "<=", f(*s.R[r])[:260], "<=", s.ru[r])

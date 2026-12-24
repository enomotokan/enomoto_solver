"""同じサブ MIP どうし (切と入の始めの 1 本。ここまでは親の道筋が同じ) の比べ: python3 first_sub.py ログの置き場...
切と入のログの組ごとに、自由列の数が同じときだけ、状態・ノード数・解の値・秒を並べ、入の解の良い・悪い・同じの数と符号検定の p を出す。"""
import glob, gzip, math, os, re, sys
from ceil_ana import X
def first(f):
    for l in gzip.open(f, "rt", errors="replace"):
        if m := X.match(l): return int(m[1]), m[3], int(m[4]), None if m[5] == "None" else float(m[5][5:-1]), float(m[6])
C = [0, 0, 0]; Q = {}
for d in sys.argv[1:]:
    for f in sorted(glob.glob(f"{d}/off_*_t*.log.gz")):
        g = f.replace("/off_", "/on_")
        if not os.path.exists(g): continue
        a, b = first(f), first(g)
        if not a or not b or a[0] != b[0]: continue
        u, v = (math.inf if x[3] is None else x[3] for x in (a, b))
        k = 2 if u == v or abs(u - v) <= 1e-9 * abs(u) else (0 if v < u else 1); C[k] += 1
        p = re.match(r"off_(.*)_s\d+_t\d+\.log", os.path.basename(f))[1]; Q.setdefault(p, []).append((1, -1, 0)[k])
        if k < 2: print("良" if k == 0 else "悪", os.path.basename(f)[4:-7], f"自由 {a[0]}", "切", *a[1:], "| 入", *b[1:])
pv = lambda x, y: min(1, 2 * sum(math.comb(x + y, i) for i in range(min(x, y) + 1)) / 2 ** (x + y))
print(f"組: 入が良い {C[0]}・悪い {C[1]}・同じ {C[2]}、符号検定 p = {pv(*C[:2]):.3f}")
s = [sum(v) for v in Q.values()]; x, y = sum(t > 0 for t in s), sum(t < 0 for t in s)
print(f"問題 (種をまとめる): 良い {x}・悪い {y}・同じ {len(s) - x - y}、p = {pv(x, y):.3f}")

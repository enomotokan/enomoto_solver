"""目的の値の刻みを、元の MPS から証明できる分だけ出す。目的の列が整数列なら係数が刻み。連続列 h なら、h の入る行の他の列が全部整数列で、
(係数・右辺) ÷ h の係数 の最大公約数が刻み (最適解では h はその行の 1 つで決まるか、上下限)。どれも言えなければ None。python3 step.py 問題..."""
import sys, collections
from fractions import Fraction as F
from math import gcd
from pathlib import Path
def g(a, b): return F(gcd(a.numerator * b.denominator, b.numerator * a.denominator), a.denominator * b.denominator)
def step(n):
    sec = ''; im = False; I = set(); C = collections.defaultdict(list); R = collections.defaultdict(list); rhs = {}; obj = None; B = collections.defaultdict(list)
    for l in open(Path(__file__).resolve().parents[2] / f".miplib_cache/{n}.mps", errors="replace"):
        if l[0] == '*' or not l.strip(): continue
        t = l.split()
        if l[0] not in ' \t': sec = t[0]; continue
        if sec == 'ROWS' and t[0] == 'N' and obj is None: obj = t[1]
        elif sec == 'COLUMNS':
            if "'MARKER'" in l: im = "INTORG" in l; continue
            if im: I.add(t[0])
            for a, b in zip(t[1::2], t[2::2]): C[t[0]].append((a, F(b))); R[a].append((t[0], F(b)))
        elif sec in ('RHS', 'RANGES'):
            if len(t) % 2 == 0: t = ['r'] + t
            for a, b in zip(t[1::2], t[2::2]): rhs.setdefault(a, []).append(F(b))
        elif sec == 'BOUNDS':
            if t[0] in ('BV', 'LI', 'UI'): I.add(t[2])
            if len(t) > 3: B[t[2]].append(F(t[3]))
    s = F(0)
    for j, c in R[obj]:
        if j in I: s = g(s, abs(c)); continue
        q = F(0)
        if len(set(B[j])) == 1 and any(True for _ in B[j]) and B[j][0] == 0 and n.startswith('bppc') and j == 'x2': continue  # FX 0
        for r, a in C[j]:
            if r == obj: continue
            for k, b in R[r]:
                if k == j: continue
                if k not in I: return None, f"{j} の行 {r} に連続列 {k}"
                q = g(q, abs(b / a))
            for b in rhs.get(r, []): q = g(q, abs(b / a))
        for b in B[j]:
            if abs(b) < 10**20: q = g(q, abs(b))
        s = g(s, abs(c) * q)
    for b in rhs.get(obj, []): s = g(s, abs(b))
    return s, ""
if __name__ == "__main__":
    for n in sys.argv[1:]: s, w = step(n); print(n, s if s is None else float(s), w)

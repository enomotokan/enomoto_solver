"""chromaticindex の部品 (12 節点のブロック) 1 つが 3 色で辺彩色できるかを総当たりで調べる (README の 1 節)。
境界の辺 (前後のブロックへの辺) の色は自由にし、部品の中の節点 (次数 3) では 3 色がちょうど 1 回ずつ現れることを課す。
使い方: python analysis/deep_chromatic_20261203/block.py 問題名 ブロック番号
"""
import itertools
import re
import sys

name = sys.argv[1] if len(sys.argv) > 1 else "chromaticindex512-7"
k = int(sys.argv[2]) if len(sys.argv) > 2 else 1
B = 12
edges = set()
for l in open(f".miplib_cache/{name}.mps"):
    m = re.match(r"\s+x(\d+)_(\d+)_\d", l)
    if m:
        edges.add((int(m.group(1)), int(m.group(2))))
S = set(range(k * B, (k + 1) * B))
E = sorted(e for e in edges if e[0] in S or e[1] in S)
inner = [e for e in E if e[0] in S and e[1] in S]
bnd = [e for e in E if not (e[0] in S and e[1] in S)]
deg = {v: sum(v in e for e in edges) for v in S}
print("ブロック", k, "内の辺", len(inner), "境界の辺", bnd, "次数", sorted(set(deg.values())))
col = {}
sols = []


def ok(v):
    cs = [col[e] for e in E if v in e and e in col]
    return len(cs) == len(set(cs))


def rec(i):
    if i == len(E):
        sols.append(tuple(col[e] for e in bnd))
        return
    e = E[i]
    for c in range(3):
        col[e] = c
        if all(ok(v) for v in e if v in S):
            rec(i + 1)
        del col[e]


rec(0)
print("3 色の塗り方の数", len(sols), "境界の色の組", sorted(set(sols))[:12])

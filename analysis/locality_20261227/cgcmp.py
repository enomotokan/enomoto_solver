"""cachegrind の出力を関数ごとに並べる: python3 cgcmp.py 出力の場所 問題 腕名,... (百万回。L1 = D1mr + D1mw、L2 = DLmr + DLmw)"""
import re, sys
from collections import defaultdict
d, cols, top = sys.argv[1], sys.argv[2].split(","), 16
def load(f):
    T = defaultdict(lambda: [0, 0, 0]); ev = fn = None
    for l in open(f, errors="replace"):
        if l.startswith("events:"): ev = l.split()[1:]; ix = {e: i for i, e in enumerate(ev)}
        elif l.startswith("fn="): fn = l[3:].strip()
        elif l[0].isdigit() and fn:
            v = [int(x) for x in l.split()[1:]]; v += [0] * (len(ev) - len(v)); t = T[fn]
            t[0] += v[ix["Ir"]]; t[1] += v[ix["D1mr"]] + v[ix["D1mw"]]; t[2] += v[ix["DLmr"]] + v[ix["DLmw"]]
    return T
def nice(n):
    n = re.sub(r"\.llvm\.\d+$", "", n); k = re.findall(r"\d+([a-zA-Z_][a-zA-Z_0-9]*)", n) if n.startswith("_R") else [n.split("::")[-2] + "::" + n.split("::")[-1]] if "::" in n else [n]
    return "::".join(k[-2:])[:60]
R = {c: load(f"{d}/{c}.cg") for c in cols}
G = {c: defaultdict(lambda: [0, 0, 0]) for c in cols}
for c in cols:
    for n, v in R[c].items():
        for t in (G[c][nice(n)], G[c]["(合計)"]):
            for i in range(3): t[i] += v[i]
names = sorted({n for c in cols for n in G[c]}, key=lambda n: -max(G[c][n][2] for c in cols))[:top]
print("| 関数 | " + " | ".join(f"{c} 命令 / L1 / L2" for c in cols) + " |\n|" + "---|" * (len(cols) + 1))
for n in names: print(f"| {n} | " + " | ".join(f"{G[c][n][0] / 1e6:.0f} / {G[c][n][1] / 1e6:.1f} / {G[c][n][2] / 1e6:.2f}" for c in cols) + " |")

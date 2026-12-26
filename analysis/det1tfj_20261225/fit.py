"""fjwork.jsonl の FJ2 の仕事の内訳から、秒を合わせる重み (ns、負は使わない) を相対誤差の 2 乗で求める。"""
import json, re, sys
from pathlib import Path
import numpy as np
from scipy.optimize import nnls
R = re.compile(r"FJ2.*?, (\d+) nonzeros, (\d+) steps.*?work \[n (\d+) e (\d+) col (\d+) wrow (\d+) mrow (\d+) sel (\d+) build ([\d.]+)s\], ([\d.]+)s")
O = re.compile(r"FJ-old: (\d+) steps, work (\d+) .*?scan (\d+), found (\w+), ([\d.]+)s")
X = []; Q = []; B = []
for l in open(Path(__file__).resolve().parent / "fjwork.jsonl"):
    r = json.loads(l)
    for t in r["raw"]:
        if m := R.search(t):
            nz, st, n, e, col, w, mr, sel, b, s = map(float, m.groups())
            if b > .05: B.append((r["problem"], nz, n, b))
            if s > .3: X.append((r["problem"], nz, n, st, e, col, w, mr, sel, s))
        if m := O.search(t): Q.append((r["problem"], *map(float, (m[1], m[2], m[3], m[5])), m[4]))
def fit(name, cols, s):
    A = np.array(cols).T / np.array(s)[:, None]; c, _ = nnls(A, np.ones(len(s))); p = A @ c
    print(name, "重み", np.round(c, 2), "見積もり/実測 最小 %.2f 中央 %.2f 最大 %.2f 散らばり %.3f" % (p.min(), np.median(p), p.max(), np.std(np.log(p)))); return p
c = list(zip(*X)); s = c[9]; a = {k: np.array(v) for k, v in zip(("nz", "n", "st", "e", "col", "w", "mr", "sel"), c[1:9])}
print("FJ2", len(X), "回", len(set(c[0])), "問")
fit("e だけ", [a["e"]], s)
fit("e, w+mr", [a["e"], a["w"] + a["mr"]], s)
fit("e, w, mr", [a["e"], a["w"], a["mr"]], s)
fit("e, w, mr, col, sel", [a["e"], a["w"], a["mr"], a["col"], a["sel"]], s)
fit("e, w, mr, col, sel, st", [a["e"], a["w"], a["mr"], a["col"], a["sel"], a["st"]], s)
big = np.log2(np.maximum(a["n"] / 2**16, 1)); print("e, e*log2(n/65536), ...")
p = fit("  +大きさ", [a["e"], a["e"] * big, a["w"], a["mr"], a["col"], a["sel"]], s)
if len(sys.argv) > 1:
    for x, q in sorted(zip(X, p), key=lambda t: t[1]): print("%-28s nz %.1e n %.1e st %.1e e %.1e col %.1e w %.1e mr %.1e sel %.1e s %.2f 比 %.2f" % (*x, q))
print("組み立て: ns/非零", sorted(round(b * 1e9 / nz, 1) for _, nz, _, b in B))
Q = [q for q in Q if q[4] > .02]
if Q:
    c = list(zip(*Q)); fit("旧 work", [c[2]], c[4]); fit("旧 work, scan", [c[2], c[3]], c[4])
    for q in Q: print(q)

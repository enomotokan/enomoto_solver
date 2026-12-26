"""fjwork.jsonl (版 j3) の FJ2 の仕事の内訳から、秒を合わせる重み (ns、負は使わない) を相対誤差の 2 乗で求める。引数 v で 1 回ごとの表も出す。"""
import json, re, sys
from pathlib import Path
import numpy as np
from scipy.optimize import nnls
R = re.compile(r"FJ2.*?, (\d+) nonzeros, (\d+) steps.*?work \[n (\d+) e (\d+) col (\d+) wrow (\d+) mrow (\d+) sel (\d+) flip (\d+) jump (\d+) build ([\d.]+)s\], ([\d.]+)s")
O = re.compile(r"FJ-old: (\d+) steps, work (\d+) .*?scan (\d+), found (\w+), ([\d.]+)s")
K = "nz st n e col w mr sel flip jump b s".split(); X = []; P = []; Q = []
for l in open(Path(__file__).resolve().parent / "fjwork.jsonl"):
    r = json.loads(l)
    for t in r["raw"]:
        if (m := R.search(t)) and float(m[12]) > .3: X.append(list(map(float, m.groups()))); P.append(r["problem"])
        if (m := O.search(t)) and float(m[5]) > .02: Q.append((r["problem"], *map(float, (m[1], m[2], m[3], m[5]))))
a = dict(zip(K, np.array(X).T)); ns = a["s"] * 1e9; pr = np.array(P); print("FJ2", len(X), "回", len(set(P)), "問")
W = np.array([1 / np.sqrt(P.count(p)) for p in P])  # 問題ごとに同じ重さ
def fit(name, ks, y=ns, d=a, w=W, show=True):
    A = np.array([d[k] for k in ks]).T / y[:, None]; c, _ = nnls(A * w[:, None], w); p = A @ c
    if show:
        cv = np.zeros(len(y))
        if len(y) == len(pr):  # 1 問ずつ抜いた見積もり
            for q in set(P): i = pr == q; cv[i] = A[i] @ nnls(A[~i] * w[~i, None], w[~i])[0]
        else: cv = p
        print("%-34s %-46s 比 %.2f〜%.2f 散らばり %.3f 抜いて %.3f" % (name, np.round(c, 2), p.min(), p.max(), np.std(np.log(p)), np.std(np.log(np.maximum(cv, 1e-9)))))
    return p
a["r"] = a["w"] + a["mr"]
for ks in ("e", "e r", "e w mr", "e flip", "e jump", "e r flip", "e r jump", "e flip jump", "e r flip jump", "e w mr flip jump", "e w mr flip jump sel col st"): p = fit(ks, ks.split())
if len(sys.argv) > 1:
    p = fit("e r flip jump", ["e", "r", "flip", "jump"], show=False)
    for i in np.argsort(p): print("%-28s n %.0e e %.1e r %.1e flip %.1e jump %.1e s %.2f ns/e %.1f 比 %.2f" % (P[i], a["n"][i], a["e"][i], a["r"][i], a["flip"][i], a["jump"][i], a["s"][i], ns[i] / a["e"][i], p[i]))
q = dict(zip(("st", "work", "scan", "s"), np.array([x[1:] for x in Q]).T)); y = q["s"] * 1e9; o = np.ones(len(y)); print("旧局所探索", len(Q), "回")
for ks in ("work", "work scan"): fit(ks, ks.split(), y, q, o)

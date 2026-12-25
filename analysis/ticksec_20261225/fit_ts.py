"""LU 以外の双対の秒を、反復の数と触った数の重み付きの和で相対誤差の非負最小二乗に当て、散らばりが数えの形でどこまで縮むかを見る (重みは提案しない)。
内点法は段 (ipm + ipm_fac + ipm_sol) の CPU 秒と手間を並べる。python3 fit_ts.py"""
import json, math, statistics as st
import numpy as np
from fn_ts_re import BUILD, LU, LP
rows = []; ipm = []
for f in ("ts2_p58.jsonl", "ts2_heavy.jsonl", "ts2_ipm.jsonl"):
    for l in open(f):
        r = json.loads(l)
        if not r["tk"]:
            continue
        c = t = 0.0
        for k, v in r["tk"].items():
            if k.split(":")[-1].startswith("ipm"):
                c += v[1]; t += 16.6e-9 * v[5][9]
        if c > 0.8:
            ipm.append((r["problem"], c, t))
        if f == "ts2_ipm.jsonl":
            continue
        x = np.zeros(15); cpu = 0
        for k, v in r["tk"].items():
            if k.split(":")[-1] in ("dual", "primal", "dse"):
                cpu += v[1]; x += np.array(v[5])
        lp = sum(v for k, v in r["fn"].items() if LP.search(k) and not LU.search(k) and not BUILD.search(k))
        if cpu > 2:
            rows.append((r["problem"], lp, x))
y = np.array([r[1] for r in rows])


def nn(A):
    """相対誤差の非負最小二乗 (列を外していく小さな能動集合)"""
    M = A / y[:, None]; use = list(range(A.shape[1]))
    while True:
        w = np.linalg.lstsq(M[:, use], np.ones(len(y)), rcond=None)[0]
        if (w >= 0).all():
            break
        use.pop(int(np.argmin(w)))
    full = np.zeros(A.shape[1]); full[use] = w
    return full, y / (A @ full)


X = np.array([r[2] for r in rows]) * 1e-9
sd = lambda q: f"log の標準偏差 {st.pstdev([math.log(v) for v in q]):.2f}、最小 {min(q):.2f}、最大 {max(q):.2f}"
for nm, A in (("今の数え (反復・LP)", X[:, [6, 0]]), ("`l` (反復・LP + 触った数)", np.c_[X[:, 6], X[:, 0] + X[:, 10:15].sum(1)]), ("種類ごと (反復・LP・5 種)", X[:, [6, 0, 10, 11, 12, 13, 14]])):
    w, q = nn(A); print(f"- {nm}: 重み (ns) {np.round(w, 2).tolist()}、{sd(q)}")
print("\n| 問題 | 内点法の CPU 秒 | 手間の秒 | 秒 ÷ tick |\n|---|---|---|---|")
for p, c, t in sorted(ipm, key=lambda e: e[1] / e[2]):
    print(f"| {p} | {c:.1f} | {t:.1f} | {c / t:.2f} |")

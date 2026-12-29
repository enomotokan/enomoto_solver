"""lptick.py のデータで、LP の手間の重みを当てはめる: python3 lptick_fit.py <置き場>…。秒 = Σ 重み × 量 を、相対誤差 (1/(秒 + 0.05)) の非負の最小二乗で解く。
段: ipm (内点法)、push (クロスオーバー。内点法の終わりから終わりまで)、simplex (二段解法)。5 分割の外した側の「手間/秒」の比も出す"""
import glob, json, re, sys
from pathlib import Path
import numpy as np
from scipy.optimize import nnls
D = {"ipm": [], "push": [], "simplex": []}
for f in sorted(x for d in sys.argv[1:] for x in glob.glob(d + "/*.*")):
    if f.endswith(".mps"): continue
    p = Path(f); last = None
    for l in open(f, errors="replace"):
        m = re.match(r"LPTK (\w+) (\S+) raw (\[.*?\]) lt (\[.*?\]) ipmc (\[.*?\])", l)
        if not m: continue
        k, t = m[1], float(m[2]); v = np.array(json.loads(m[3]) + json.loads(m[4]) + json.loads(m[5]), float)
        if last is not None:
            s = {"ipm_end": "ipm", "megiddo_end": "push", "xo_end": "push", "simplex_end": "simplex"}.get(k)
            if last[0] in ("megiddo_end", "ipm_end") and k == "simplex_start": s = "push"
            if s == "ipm" and last[0] == "ipm_end": s = None
            if s == "push" and last[0] == "xo_start": s = None  # 内点法の途中で時間切れ
            if s and t - last[1] > 0.02: D[s].append((p.stem, t - last[1], v - last[2]))
        last = (k, t, v)
def rep(n, r):
    r = np.sort(r); q = lambda x: r[int(x * (len(r) - 1))]
    print(f"  {n}: 手間/秒 中央 {q(.5):.2f} 幾何平均 {np.exp(np.log(np.maximum(r, 1e-3)).mean()):.2f} 10%〜90% {q(.1):.2f}〜{q(.9):.2f} 最小・最大 {r[0]:.3f} {r[-1]:.1f} |log2|>1 の数 {(np.abs(np.log2(np.maximum(r, 1e-3))) > 1).sum()}/{len(r)}")
def fit(X, t):
    s = 1 / (t + 0.05); sc = np.maximum(X.max(0), 1e-300); w, _ = nnls((X / sc) * s[:, None], t * s, maxiter=10000); return w / sc
def go(seg, names, cols, old=None):
    R = D[seg]; t = np.array([r[1] for r in R]); X = np.array([[c(r[2]) for c in cols] for r in R]); print(f"== {seg} {len(R)} 区間 {t.sum():.0f} 秒")
    if old is not None: rep("今の重み", X @ np.array(old) * 1e-9 / t)
    w = fit(X, t); rep("当てはめ", X @ w / t); print("  重み (ns)", {n: round(float(x) * 1e9, 4) for n, x in zip(names, w)})
    ps = sorted({r[0] for r in R}); g = np.array([ps.index(r[0]) % 5 for r in R]); z = np.zeros(len(t))
    for k in range(5): z[g == k] = X[g == k] @ fit(X[g != k], t[g != k])
    rep("外した側", z / t)
    e = X @ w / t; o = np.argsort(np.abs(np.log(np.maximum(e, 1e-6))))[::-1][:12]; print("  外れ", [(R[i][0], round(t[i], 2), round(float(e[i]), 2)) for i in o])
I = lambda k: (lambda v: v[k])
ip = ["trip", "amd", "metis", "flops", "asm", "fnz", "tri", "btri", "wood", "vec", "nsol", "dim"]
if D["ipm"]: go("ipm", ip, [I(14 + i) for i in range(12)])
if not D["simplex"]: sys.exit()
LP, IT, LU, LUM = 0, 6, 7, 8; y = lambda v: v[LP] - v[9] - v[10] - v[12] - v[13]
W = [3.48, 9063.0, 2.11, 2.11]
print("二段解法: y (疎な道で実際に触った数)"); go("simplex", ["lp", "it", "lu", "lum"], [y, I(IT), I(LU), I(LUM)], W)
print("二段解法: yl (比のテストなどの走査も)"); go("simplex", ["lp", "it", "lu", "lum"], [I(LP), I(IT), I(LU), I(LUM)], W)
print("二段解法: 量を分けて"); go("simplex", ["lp", "it", "lu", "lum", "ratio", "dupd", "chk", "setup"], [y, I(IT), I(LU), I(LUM), I(9), I(10), I(12), I(13)])
go("push", ["lp", "it", "lu", "lum"], [I(LP), I(IT), I(LU), I(LUM)], W)

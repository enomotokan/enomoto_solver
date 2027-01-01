"""B の種 1〜3 のまとめと、悪くなる問題を def の途中の量で見分けられるか: python3 ana_b2.py → b2.txt。
手間の比 = 同じ下界までの手間 (腕 / def)。途中の量は def の手間の 1/4 の時点: 効いた割合 ema、1 回の伸び、分離の手間の割合、成果/手間 = (1 回の伸び×回数/分離の手間) ÷ (木の下界の伸び/全体の手間)。"""
import contextlib, io, math, sys
import numpy as np
with contextlib.redirect_stdout(io.StringIO()): import ana_b as B
S = ["", "_s2", "_s3"]; P = B.ALL; n_ = lambda v: "—" if v is None else f"{v:.2f}"
def cmp(p, a, s):
    T, U = B.traj("def" + s, p), B.traj(a + s, p)
    if len(T) < 2 or len(U) < 2: return None
    z0, ub = T[0]["lb"], T[0]["ub"]; c = lambda v: max(0., min(1., (v - z0) / max(ub - z0, 1e-12)))
    for X, b in ((T, "def"), (U, a)):
        if B.R.get((p, b + s), {}).get("result", {}).get("status") in ("optimal", "infeasible"): X.append(dict(X[-1], lb=ub, k=X[-1]["k"] * 1.0001))
    k = min(T[-1]["k"], U[-1]["k"]); d = 100 * (c(B.at(U, k)) - c(B.at(T, k))); t = min(T[-1]["lb"], U[-1]["lb"]); f = lambda X: next(x for x in X if x["lb"] >= t - 1e-9 * abs(t)); i, j = f(T), f(U)
    return d, (j["n"] / max(1, i["n"]) if c(t) > .001 else None), (j["k"] / i["k"] if c(t) > .001 else None)
def feat(p, s=""):
    T = B.traj("def" + s, p)
    if len(T) < 2: return None
    i = next(x for x in T if x["k"] >= T[-1]["k"] / 4); o = T[0]; g = 100 * i["rs"] / max(1, i["rc"]); gp = (i["lb"] - o["lb"]) / max(i["ub"] - o["lb"], 1e-12)
    return dict(ema=i["ema"], 一回の伸び=g, 分離の割合=i["ck"] / i["k"], 成果手間=(i["rs"] / max(i["ck"], 1e-9)) / max(gp / i["k"], 1e-30) if gp > 1e-4 else None)
P16 = [p for p in P if (p, "def_s2") in B.R]
print("| 問題 | 群 | x2 の点差 種1・2・3 | x2 の手間の比 | x4 の点差 | x4 の手間の比 |\n|---|---|---|---|---|---|")
C = {}
for p in P16:
    row = []
    for a in ("x2", "x4"):
        C[p, a] = c = [cmp(p, a, s) for s in S]; row += ["・".join("—" if x is None else f"{x[0]:+.0f}" for x in c), "・".join("—" if x is None else n_(x[2]) for x in c)]
    print(f"| {p} | {B.GROUP[p]} | " + " | ".join(row) + " |")
for a in ("x2", "x4"):
    for nm, h in (("5 点以上良い", lambda x: x[0] >= 5), ("5 点以上悪い", lambda x: x[0] <= -5), ("手間 1 割以上減", lambda x: x[2] and x[2] <= .9), ("手間 1 割以上増", lambda x: x[2] and x[2] >= 1.1)):
        for lab, z in (("3 種とも", all),): w = [p for p in P16 if z(x is not None and h(x) for x in C[p, a])]; print(f"\n{a} {nm} {lab}: {len(w)} {w}; 種ごと {[sum(1 for p in P16 if C[p,a][i] and h(C[p,a][i])) for i in range(3)]}", end="")
    G = [math.exp(np.mean([math.log(x[2]) for x in C[p, a] if x and x[2]])) for p in P16]; print(f"\n{a} 手間の比の幾何平均 (16 問 3 種) {math.exp(np.mean(np.log(G))):.2f}")
print("\n見分け: 途中の量と、手間の比 (種の幾何平均) の順位の相関。見分ける力 = 手間 1 割増の問題とそうでない問題を並べて正しく順がつく割合 (0.5 = でたらめ)")
rk = lambda v: np.argsort(np.argsort(v)).astype(float)
print("| 腕 | 量 | 問題の数 (うち 1 割増) | 順位の相関 | 見分ける力 |\n|---|---|---|---|---|")
for a in ("x2", "x4", "inf", "all"):
    Y, F = [], []
    for p in P:
        c = [cmp(p, a, s) for s in (S if p in P16 and a in ("x2", "x4") else S[:1])]; c = [x[2] for x in c if x and x[2]]; f = feat(p)
        if c and f: Y.append(math.exp(np.mean(np.log(c)))); F.append(f)
    for k in F[0]:
        z = [(f[k], y) for f, y in zip(F, Y) if f[k] is not None]; u = np.array([q[0] for q in z]); y = np.array([q[1] for q in z]); b, g = u[y >= 1.1], u[y < 1.1]
        au = np.mean([(i > j) + .5 * (i == j) for i in b for j in g]) if len(b) and len(g) else float("nan"); print(f"| {a} | {k} | {len(z)} ({len(b)}) | {np.corrcoef(rk(u), rk(y))[0,1]:+.2f} | {au:.2f} |")
print("\n| 問題 | ema | 1 回の伸び % | 分離の割合 | 成果/手間 | x2 の手間の比 (幾何平均) |\n|---|---|---|---|---|---|")
for p in P16:
    f = feat(p); print(f"| {p} | " + " | ".join(n_(v) for v in f.values()) + f" | {math.exp(np.mean([math.log(x[2]) for x in C[p,'x2'] if x and x[2]])):.2f} |")

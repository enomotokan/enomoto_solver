# w を直したときに判定が何問で替わるか。直し方は根の時点でできるもの = 見込みの出し方ごとの倍率 (その問題を除いた問題ごとの 実測 ÷ w の中央値。時間切れは下限のまま入れる) → python3 wfix.py
import json
from collections import defaultdict
from statistics import median
import sys; sys.argv = sys.argv[:1]
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): import wsum
from wsum import R, P58, N240, rows
def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); r = [0] * len(v)
    for a, i in enumerate(o): r[i] = a
    return r
def rho(x, y):
    a, b = rank(x), rank(y); n = len(a); m = (n - 1) / 2
    return sum((i - m) * (j - m) for i, j in zip(a, b)) / sum((i - m) ** 2 for i in a)
for t in (1, 4):
    G = defaultdict(lambda: defaultdict(list)); W = defaultdict(list); X = defaultdict(list)
    for x in rows(t):
        if x["w"] > 0: G[x["why"]][x["p"]].append(max(x["a"], .01) / x["w"]); W[x["p"]].append(x)
    PM = {y: {p: median(v) for p, v in g.items()} for y, g in G.items()}; allm = {p: median([max(x["a"], .01) / x["w"] for x in v]) for p, v in W.items()}
    dn = {p: v for p, v in W.items() if all(x["done"] for x in v)}
    print(f"\n#### {t}T: w と実測の順位相関 (解けた {len(dn)} 問の中央値) {rho([median(x['w'] for x in v) for v in dn.values()], [median(x['a'] for x in v) for v in dn.values()]):.2f}; 倍率 " + "、".join(f"{y} {median(m.values()):.2f} ({len(m)} 問)" for y, m in PM.items()))
    def fac(p, y):
        m = [v for q, v in PM.get(y, {}).items() if q != p]
        return median(m) if len(m) >= 5 else median([v for q, v in allm.items() if q != p])
    up, down, tot, nr = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
    for r in R:
        if r["t"] != t or r["nl"]: continue
        for d in r["dec"]:
            _, w, why, s, c, m, res, left, cut, v = d
            if w <= 0 or s <= 0: continue
            new = w * fac(r["p"], why) * s >= c; old = w * s >= c   # RSTPREV などの止めは同じとみて、式の判定だけを比べる
            tot[r["p"]] += 1; nr[r["p"]] += old; up[r["p"]] += new and not old; down[r["p"]] += old and not new
    U = {p for p in tot if up[p] * 2 >= tot[p] - nr[p] > 0}; Dn = {p for p in tot if nr[p] and down[p] * 2 >= nr[p]}
    print(f"倍率を掛けると 見送り → 再スタート {len(U)} 問 (P58 {len(U & P58)}): {sorted(U)}\n  再スタート → 見送り {len(Dn)} 問 (P58 {len(Dn & P58)}): {sorted(Dn)}")
    # 再スタートした走: 判定から後の全部 (次の前処理・根を含む) を w と比べる
    Z = defaultdict(list)
    for r in R:
        if r["t"] != t or r["nl"] or r["lim"] is None or r["st"] not in ("Optimal", "Infeasible"): continue
        end = r["tk"] if t == 1 else r["T"]
        i = next((i for i, d in enumerate(r["dec"]) if d[6]), None)
        if end is None or i is None or r["dec"][i][1] <= 0: continue
        d = r["dec"][i]; Z[r["p"]].append((max(end - (r["lim"] - d[7]), .01) / d[1], 1 - d[3], end - (r["lim"] - d[7])))
    z = {p: median(a for a, *_ in v) for p, v in Z.items()}; print(f"再スタートした (解けた) {len(z)} 問の 後の全部 ÷ w: {wsum.q(z.values())}")
    # 同じ問題で、再スタートした走と見送った走の両方がある: 全体の秒の比

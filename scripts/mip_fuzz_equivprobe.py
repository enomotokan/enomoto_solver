"""プロービングでしか見えない同値な 0-1 列の組を必ず含む乱数の問題で、MIP の結果を HiGHS と比べる
(analysis/pregdtime_20261227、試作 ENOMOTO_MIP_PREGD の `d`・`e` の検査用)。

使い方: python3 scripts/mip_fuzz_equivprobe.py 件数 [開始シード] [大きさの倍率、既定 3]
- 0-1 列の文字 (列か、その否定) の輪 l1 ⇒ l2 ⇒ … ⇒ l1 (長さ 2〜4) を何個か入れる。含意は 0-1 の 1 行・連続列を挟んだ 2 行
  (a l1 ≤ w ≤ b l2)・ナップサックの 1 行・補助の 0-1 列を挟んだ 2 行のどれかで書くので、輪の列は全部同値 (反転を含む) になる。
- 輪の列を、クリークの行・ナップサック・連続列の可変上限 (w ≤ M y、含意の境界になる) で互いに・ほかの列と結ぶ。
- プロービングで固定できる列 (p ⇒ q と p ⇒ ¬q) も入れる。
- 決め打ちの点を通すので 9 割は実行可能。残りは右辺をずらす。
比べ方は mip_fuzz_pairrow.py と同じ。
"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import highs, ours, viol

inf = float("inf")
SCALE = int(sys.argv[3]) if len(sys.argv) > 3 else 3


def gen(seed):
    g = random.Random(seed)
    lo, up, c, it, x0, rows, rlo, rup = [], [], [], [], [], [], [], []

    def var(l, u, i, v, cost):
        lo.append(float(l)); up.append(float(u)); it.append(i); x0.append(float(v)); c.append(float(cost)); return len(lo) - 1

    def add(r, l, u):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        rows.append([(j, v) for j, v in sorted(d.items()) if v != 0.0]); rlo.append(l); rup.append(u)

    # 文字 (列, 否定か) の一次式: 値 = 定数 + 係数 * x
    lin = lambda t, a: ([(t[0], -a if t[1] else a)], a if t[1] else 0.0)
    val = lambda r: sum(v * x0[j] for j, v in r)

    def le(p, a, q, b, s=1.0):  # a p ≤ b q (p, q は文字)
        (r1, k1), (r2, k2) = lin(p, a * s), lin(q, -b * s)
        add(r1 + r2, -inf, -(k1 + k2))

    B = []
    for _ in range(g.randint(1, 4 * SCALE)):
        v0 = g.randint(0, 1); L = []
        for _ in range(g.randint(2, 4)):
            neg = g.random() < 0.3
            L.append((var(0, 1, True, 1 - v0 if neg else v0, g.randint(-9, 9)), neg))
        B += L
        for p, q in zip(L, L[1:] + L[:1]):
            k = g.random()
            if k < 0.25: le(p, 1.0, q, 1.0)
            elif k < 0.6:
                a = float(g.randint(1, 6)); b = a + g.randint(0, 6)
                w = var(0, b if g.random() < 0.7 else 50, False, a * v0, g.choice([0, 0, 1, -1]))
                (r, s) = lin(p, a); add(r + [(w, -1.0)], -inf, -s)
                (r, s) = lin(q, -b); add(r + [(w, 1.0)], -inf, -s)
            elif k < 0.8:
                z = (var(0, 1, True, v0, g.randint(-2, 2)), False); le(p, 1.0, z, 1.0); le(z, 1.0, q, 1.0)
            else:  # ナップサック: 5 p + 3 (1 - q) + 2 y ≤ 7
                y = g.choice(B)[0]; (r1, s1), (r2, s2) = lin(p, 5.0), lin((q[0], not q[1]), 3.0)
                m = 0.0 if y in (p[0], q[0]) else (2.0 if x0[y] == 0 or not v0 else 0.0)
                add(r1 + r2 + [(y, m)], -inf, 7.0 - s1 - s2)
    for _ in range(g.randint(2, 7 * SCALE)): B.append((var(0, 1, True, g.randint(0, 1), g.randint(-9, 9)), False))
    # プロービングで固定できる列: p ⇒ q と p ⇒ ¬q を連続列を挟んで書く (固定が出ると前処理のかけ直しの判定に進み、早く戻る道を通る)
    for _ in range(g.randint(0, 2 * SCALE)):
        p = (var(0, 1, True, 0, g.randint(-9, 9)), False); q = g.choice(B)
        for t in (q, (q[0], not q[1])):
            a = float(g.randint(1, 6)); w = var(0, 50, False, a if x0[t[0]] != t[1] else 0.0, 0)
            le(p, a, t, a + 1) if g.random() < 0.3 else (add([(p[0], a), (w, -1.0)], -inf, 0.0), (lambda r: add(r[0] + [(w, 1.0)], -inf, -r[1]))(lin(t, -(a + g.randint(0, 3)))))
        B.append(p)
    lit = lambda: (lambda t: (t[0], t[1] ^ (g.random() < 0.3)))(g.choice(B))
    n0 = len(rows)
    for _ in range(g.randint(2 * SCALE, 8 * SCALE)):
        k = g.random(); T = {t[0]: t for t in (lit() for _ in range(g.randint(2, 5)))}.values()
        co = [1.0] * len(T) if k < 0.5 else [float(g.randint(1, 9)) for _ in T]
        r, s = [], 0.0
        for t, a in zip(T, co): q, k2 = lin(t, a); r += q; s += k2
        v = val(r); one = 1.0 - s
        if k < 0.5 and v <= one: add(r, one if v == one and g.random() < 0.3 else -inf, one)
        else: add(r, v - g.randint(0, 3) if g.random() < 0.4 else -inf, v + g.randint(0, 3))
    for _ in range(g.randint(0, 3 * SCALE)):  # 可変上限のある連続列 (含意の境界): w ≤ M p + m q、Σ w ≥ 需要
        W = []
        for _ in range(g.randint(1, 3)):
            t = lit(); M = float(g.randint(2, 20)); (r, s) = lin(t, -M); cap = -val(r) - s
            w = var(0, M + g.randint(0, 5), False, round(cap * g.random(), 1), g.randint(-3, 3)); add(r + [(w, 1.0)], -inf, -s); W.append(w)
        v = sum(x0[w] for w in W); add([(w, 1.0) for w in W], v - g.randint(0, 2), v + g.randint(1, 8) if g.random() < 0.5 else inf)
    if g.random() < 0.1:
        i = g.randrange(n0, len(rows)); d = float(g.choice([-2, -1, 1, 2])); rlo[i] += d; rup[i] += d
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = refbad = 0; t0 = time.time(); stats = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        H = [highs(lp), highs(lp, True)]; os_, oo, ox = ours(lp)
        k = {"Optimal": "optimal", "Infeasible": "infeasible"}.get(H[0][0], H[0][0]); stats[k] = stats.get(k, 0) + 1
        agree = lambda h: {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h[0], h[0]) == os_ and (os_ != "optimal" or abs(h[1] - oo) <= 1e-6 * (1 + abs(h[1])))
        ov = viol(lp, ox) if ox else None
        if (agree(H[0]) or agree(H[1])) and (ov is None or ov[0] <= 1e-6):
            continue
        hv = [v for v in (viol(lp, h[2]) for h in H if h[2]) if v[0] <= 1e-6]
        best = min((v[1] for v in hv), default=None)
        if (ov is not None and ov[0] > 1e-6) or (best is not None and (os_ != "optimal" or ov[1] > best + 1e-6 * (1 + abs(best)))):
            bad += 1
            if bad <= 10:
                print("seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
        else:
            refbad += 1
            if refbad <= 5:
                print("ref seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
    print("bad", bad, "of", N, stats, "ref_bad", refbad, "time %.1f" % (time.time() - t0))

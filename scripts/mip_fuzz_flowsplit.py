"""流れの網と切り替えを必ず含む小さい問題で、MIP の結果を全列挙 (整数列の全部の組み合わせ × 残りの LP を HiGHS で) と比べる (analysis/reform_20261229/1_flowsplit、試作 FLOWSPLIT の検査用)。

使い方: python3 scripts/mip_fuzz_flowsplit.py 件数 [開始シード]   (札は環境変数でそのまま渡す。例 ENOMOTO_MIP_FLOWSPLIT=1)
- 形: ロットサイズ (未納・2 段・輪つき)、有向の網、輸送 (施設)。切り替えは 1 本ずつ・枝をまとめた行・整数列の和 (容量の部品)・裏返した y・連続列を挟むつなぎ。
- 行は倍率と向きを乱し、需要の行の一部は不等式に、流れの下限は 0 でないものも混ぜる。需要は負 (出どころ) もある。"""
import itertools, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import ours, viol
import highspy, numpy as np
inf = float("inf")


def gen(seed):
    g = random.Random(seed); lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    def var(l, u, i, co): lo.append(float(l)); up.append(float(u)); it.append(i); c.append(float(co)); return len(lo) - 1
    def add(r, l, u):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        r = [(j, v) for j, v in d.items() if v]
        if r: rows.append(r); rlo.append(l); rup.append(u)
    kind = g.choice(["lot", "lot", "net", "net", "fac"]); arcs = []; dem = {}; nint = 0
    def flow(cost): return var(g.choice([0, 0, 0, 0, 1]), inf if g.random() < .7 else g.randint(4, 15), g.random() < .15 and nint < 2, cost)
    if kind == "lot":
        T, L = g.randint(3, 6), g.choice([1, 1, 2]); B = g.random() < .5; X = {}
        for l in range(L):
            for t in range(T): dem[l, t] = g.randint(0, 6) if l == 0 or g.random() < .3 else 0; X[l, t] = len(arcs); arcs.append([(l + 1, t) if l + 1 < L else None, (l, t), g.randint(0, 5), True])
            for t in range(T - 1 + (g.random() < .15)):
                arcs.append([(l, t), (l, (t + 1) % T), g.randint(0, 3), False])
                if B: arcs.append([(l, (t + 1) % T), (l, t), g.randint(1, 5), False])
        if g.random() < .5: arcs.append([(0, T - 1), None, 0, False])
    elif kind == "net":
        n = g.randint(3, 5); N = list(range(n)); dem = {i: g.choice([0, 0, 1, 2, 3, 5, -3]) for i in N}
        for _ in range(g.randint(n, 9)):
            a, b = g.sample(N, 2); arcs.append([a, b, g.randint(0, 5), g.random() < .8])
            if g.random() < .3: arcs.append([b, a, g.randint(0, 5), g.random() < .8])
        for i in N:
            if g.random() < .35: arcs.append([None, i, g.randint(0, 8), g.random() < .7])
            if g.random() < .15: arcs.append([i, None, g.randint(-1, 2), False])
    else:
        F, K = g.randint(2, 4), g.randint(2, 4); dem = {("k", k): g.randint(1, 6) for k in range(K)}
        if g.random() < .5:
            for f in range(F): dem["f", f] = 0; arcs.append([None, ("f", f), g.randint(0, 3), g.random() < .8])
        for f in range(F):
            for k in range(K): arcs.append([("f", f) if ("f", f) in dem else None, ("k", k), g.randint(0, 6), g.random() < .5])
    x = [flow(a[2]) for a in arcs]; nint = sum(it)
    for i, d in dem.items():
        r = [(x[e], 1.0) for e, a in enumerate(arcs) if a[1] == i] + [(x[e], -1.0) for e, a in enumerate(arcs) if a[0] == i]; s = g.choice([1, 1, -1, 2, .5, -3]); l = u = float(d)
        if g.random() < .2: l, u = (l, inf) if g.random() < .8 else (-inf, u)
        add([(j, v * s) for j, v in r], *((l * s, u * s) if s > 0 else (u * s, l * s)))
    S = [e for e, a in enumerate(arcs) if a[3]]; g.shuffle(S)
    while S and sum(it) < 9:
        k = g.choice([1, 1, 1, 2, 3]); G, S = S[:k], S[k:]; q = g.choice([1, 1, 1, 2]); M = [float(g.choice([3, 5, 8, 10, 20, 30])) for _ in range(q)]; r = [(x[e], float(g.choice([1, 1, 1, 2]))) for e in G]; b = sum(v * lo[j] for j, v in r) if g.random() < .9 else float(g.randint(0, 3)) + sum(v * lo[j] for j, v in r)
        ub = g.choice([1, 1, 1, 2]); y = [var(0, ub if q == 1 else 1, True, g.randint(0, 20)) for _ in range(q)]
        if len(G) == 1 and g.random() < .2 and b == 0:  # 連続列を挟む
            z = var(0, inf, False, 0); add(r + [(z, -2.0)], -inf, 0.0); r = [(z, 1.0)]
        for i, yy in enumerate(y):
            if g.random() < .2 and up[yy] == 1: c[yy] = -c[yy]; r.append((yy, M[i])); b += M[i]
            else: r.append((yy, -M[i]))
        s = g.choice([1, 1, -1]); add([(j, v * s) for j, v in r], *((-inf, b) if s > 0 else (-b, inf)))
    if g.random() < .4: J = [j for j in range(len(lo)) if it[j]]; J and add([(j, 1.0) for j in g.sample(J, min(3, len(J)))], -inf, float(g.randint(1, 3)))
    if g.random() < .4: add([(j, float(g.randint(1, 3))) for j in g.sample(x, min(3, len(x)))], -inf, float(g.randint(5, 25)))
    return lo, up, c, it, rows, rlo, rup


def brute(lp):
    """整数列を順に固定して LP。流れが整数の列は範囲が広いので、LP の代わりに HiGHS の MIP に任せる (0-1・小さい整数だけ並べる)"""
    lo, up, c, it, rows, rlo, rup = lp; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 1e-9)
    for l, u, co in zip(lo, up, c): h.addCol(co, l, u if u < inf else highspy.kHighsInf, 0, [], [])
    for r, l, u in zip(rows, rlo, rup): h.addRow(max(l, -highspy.kHighsInf), min(u, highspy.kHighsInf), len(r), np.array([j for j, _ in r], np.int32), np.array([v for _, v in r]))
    J = [j for j in range(len(lo)) if it[j] and up[j] <= 2]
    for j in range(len(lo)):
        if it[j] and up[j] > 2: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    best = None
    for v in itertools.product(*[range(int(lo[j]), int(up[j]) + 1) for j in J]):
        for j, a in zip(J, v): h.changeColBounds(j, float(a), float(a))
        h.run(); s = h.getModelStatus()
        if s == highspy.HighsModelStatus.kOptimal: z = h.getInfo().objective_function_value; best = z if best is None or z < best else best
        elif s not in (highspy.HighsModelStatus.kInfeasible,): return "unb"
    return best


if __name__ == "__main__":
    N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0; t0 = time.time(); cnt = {}
    for seed in range(st, st + N):
        lp = gen(seed); b = brute(lp)
        if b == "unb": cnt["非有界"] = cnt.get("非有界", 0) + 1; continue
        s, z, x = ours(lp); k = "解なし" if b is None else "解あり"; cnt[k] = cnt.get(k, 0) + 1
        ok = s == "infeasible" if b is None else s == "optimal" and abs(z - b) <= 2e-6 * (1 + abs(b)); w = viol(lp, x) if x else None
        if not ok or (w and w[0] > 2e-6):
            bad += 1
            if bad <= 8: print("seed", seed, "ours", s, z, "全列挙", b, "破れ", w)
    print("bad", bad, "of", N, cnt, "time %.1f" % (time.time() - t0))

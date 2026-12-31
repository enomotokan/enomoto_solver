"""値の表 (Σ z = 1 か ≤ 1、x = Σ v_k z_k) と合同 (x = r + g y、x3 = x1 + x2 など) の等式を必ず含む小さい MIP で、結果を HiGHS と比べる (analysis/congfix_20270101、試作 CONGFIX の検査用)。

使い方: ENOMOTO_MIP_CONGFIX=1 python3 scripts/mip_fuzz_cong.py 件数 [開始シード] [--edge]   (ENOMOTO_MIP_THREADS でスレッド数)
- 表を 1〜3 組。中間列 x を置くか、x なしで表の式を直に合同の行へ入れる。値は小さい整数の乱数か刻み (g の倍数を混ぜる)。`≤ 1` の組・余りが 0 でない組・同じ列が 2 つの組に入る場合も混ぜる。
- 合同の行: 表の式 + 整数列の倍数 = 余り、列どうしの和 (連鎖)、連続列を挟む定義 (整数と証明できるもの・できないもの)、0-1 列の重み付きの和。係数の倍率は 1・0.1・0.5・1/3・1000・0.001。
  `--edge` を付けると、許容の境目の形 (倍率 1e-6、1e-7〜1e-5 のずれ) も混ぜる。既定の版でも、許容の内で破れた解や HiGHS の側の誤りとして食い違うので、版どうしの比べに使う。
- ほかに不等式を 0〜3 本。右辺は決め打ちの点を通すものが 9 割。目的は乱数。
bad = HiGHS の (確かめた) 最適値と違うか、返した解が破れている (判定は mip_fuzz_bigm.py と同じ)。HiGHS の側の誤りは ref_bad。"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import highs, ours, viol
inf = float("inf"); EDGE = "--edge" in sys.argv


def gen(seed):
    g = random.Random(f"cong{seed}"); lo, up, c, it, rows, rlo, rup, x0 = [], [], [], [], [], [], [], []
    def var(l, u, i, co, x): lo.append(float(l)); up.append(float(u)); it.append(i); c.append(float(co)); x0.append(x); return len(lo) - 1
    def add(r, l, u, near=0.0):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        r = [(j, v + (g.choice([1, -1]) * g.choice([1e-7, 1e-6, 1e-5]) if near and g.random() < near else 0.0)) for j, v in d.items() if v]
        if r: rows.append(r); rlo.append(l); rup.append(u)
    val = lambda r: sum(v * x0[j] for j, v in r)
    E = []  # 表の式 (列か、表そのもの)
    G = g.choice([2, 3, 4, 5, 6, 10, 10, 12])
    for _ in range(g.randint(1, 3)):
        k = g.randint(3, 9); full = g.random() < 0.7; s = g.randrange(k) if full or g.random() < 0.7 else -1; st = g.choice([1, 1, 1, 2, G, 5])
        old = [j for j in range(len(lo)) if it[j] and up[j] == 1.0 and lo[j] == 0.0 and x0[j] == 0] if g.random() < 0.15 else []
        J = [old.pop() if old and q != s and g.random() < 0.3 else var(0, 1, True, g.randint(-9, 9), float(q == s)) for q in range(k)]; t = g.choice([1.0, 1.0, 1.0, 2.0, -1.0])
        l, u = (1.0 if full else -inf) * t, t
        add([(j, t) for j in J], min(l, u), max(l, u))
        e = [(j, float(st * g.randint(0, 12) + (g.randint(0, 3) if g.random() < 0.2 else 0))) for j in J]
        if g.random() < 0.6:
            x = var(-200, 200, g.random() < 0.8, g.randint(-2, 2) if g.random() < 0.5 else 0, val(e)); q = g.choice([1.0, 1.0, -1.0, 0.5, 2.0]); add([(j, a * q) for j, a in e] + [(x, -q)], 0.0, 0.0); e = [(x, 1.0)]
        E.append(e)
    for _ in range(g.randint(1, 4)):
        sc = g.choice([1.0] * 6 + [0.1, 0.5, 1 / 3, 1000.0, 0.001] + EDGE * [1e-6]); near = 0.1 if EDGE and g.random() < 0.05 else 0; k = g.random()
        e = [(j, a * f) for q in g.sample(E, g.randint(1, min(2, len(E)))) for f in [g.choice([1, 1, 1, -1, 2, 3])] for j, a in q]
        if k < 0.2: e += [(var(0, 1, True, g.randint(-3, 3), float(g.random() < 0.5)), float(g.randint(-12, 12))) for _ in range(g.randint(1, 2))]
        if k < 0.65:  # 表の式 = r + G y (+ G' y')。y は整数か、別の行で整数と分かる連続列か、ただの連続列
            y = []
            for _ in range(g.choice([1, 1, 2])):
                kind = g.random(); v = g.randint(-3, 9); a = float(G * g.choice([1, 1, 2, 3]))
                if kind < 0.7: y.append((var(-60, 60, True, g.randint(-3, 3), v), a))
                elif kind < 0.93:
                    w = var(-60, 60, True, g.randint(-3, 3), v); b = g.randint(-2, 2); d = var(-300 if g.random() < 0.7 else -inf, 300, False, 0, v + b); add([(d, 1.0), (w, -1.0)], b, b); y.append((d, a))
                else: y.append((var(-60, 60, False, g.randint(-3, 3), v), a))
            r = [(j, a * sc) for j, a in e + y]; v = val(r) + (sc * g.randint(1, 3) if g.random() < 0.1 else 0.0); add(r, v, v, near)
        else:  # 連鎖: 新しい列に置く
            x = var(-900, 900, g.random() < 0.8, 0, val(e)); add([(j, a * sc) for j, a in e] + [(x, -sc)], 0.0, 0.0, near); E.append([(x, 1.0)])
    for _ in range(g.randint(0, 3)):
        r = [(j, float(g.randint(-4, 4))) for j in g.sample(range(len(lo)), min(len(lo), g.randint(2, 6)))]; add(r, -inf, val(r) + g.randint(0, 6))
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    av = [a for a in sys.argv[1:] if a[0] != '-']; N = int(av[0]); start = int(av[1]) if len(av) > 1 else 0; bad = refbad = 0; t0 = time.time(); stats = {}
    for seed in range(start, start + N):
        lp = gen(seed); H = [highs(lp), highs(lp, True)]; os_, oo, ox = ours(lp); m = {"Optimal": "optimal", "Infeasible": "infeasible"}; k = m.get(H[1][0], H[1][0]); stats[k] = stats.get(k, 0) + 1
        if any(m.get(h[0], h[0]) == os_ and (os_ != "optimal" or abs(h[1] - oo) <= 1e-6 * (1 + abs(h[1]))) for h in H): continue
        hv = [v for v in (viol(lp, h[2]) for h in H if h[2]) if v[0] <= 1e-6]; best = min((v[1] for v in hv), default=None); ov = viol(lp, ox) if ox else None
        isbad = (ov is not None and ov[0] > 1e-6) or (best is not None and (os_ != "optimal" or ov[1] > best + 1e-6 * (1 + abs(best)))); bad += isbad; refbad += not isbad
        if (bad if isbad else refbad) <= 10: print("bad" if isbad else "ref", "seed", seed, "highs", [(h[0], h[1]) for h in H], "best", best, "ours", os_, oo, "viol", ov, flush=True)
    print("bad", bad, "of", N, stats, "ref_bad", refbad, "time %.1f" % (time.time() - t0)); sys.exit(bad > 0)

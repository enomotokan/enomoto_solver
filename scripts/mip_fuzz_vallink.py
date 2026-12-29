"""「どの値を選んだか」を和でつなぐ等式・不等式を必ず含む小さい 0-1 の問題で、MIP の結果を全列挙と比べる (analysis/bound18_20261229、試作 VALLINK の検査用)。

使い方: python3 scripts/mip_fuzz_vallink.py 件数 [開始シード]   (札は環境変数でそのまま渡す。例 ENOMOTO_MIP_VALLINK=sqld)
- 組 (Σx = 1 か ≤ 1、1 本だけの列もある) を 2〜5 個作り、つなぎの行を 1〜4 本入れる: 直接の等式 Σ a x + Σ b y = c、整数か連続の中間列 I を挟む定義 2〜3 本、
  不等式、3 組以上の等式。係数は小さい整数・0.1 や 1/3 の倍数・大きい値・許容の近くだけ違う値 (1e-7〜1e-5 のずれ) を混ぜる。
- ほかに、ただの行・余分な整数列・連続列 1 本 (範囲の行つき) を混ぜる。目的は乱数。右辺は決め打ちの点を通すものが 8 割。
- 0-1 列の全部の組み合わせを並べ、残り (中間列・連続列) は区間で決める。全列挙の最適値と違うか、返した解が破れていれば bad。
  許容の近くだけで答えが変わる問題 (許容 0 と 2e-6 で全列挙の答えが違う) は、2 つの値の間で、解が許容の中で実行可能ならよい。"""
import itertools, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import ours, viol
inf = float("inf")


def gen(seed):
    g = random.Random(seed); lo, up, c, it, rows, rlo, rup, x0, G = [], [], [], [], [], [], [], [], []
    def var(l, u, i, co, x): lo.append(l); up.append(u); it.append(i); c.append(co); x0.append(x); return len(lo) - 1
    def add(r, l, u):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        r = [(j, v) for j, v in d.items() if v != 0.0]
        if r: rows.append(r); rlo.append(l); rup.append(u)
    val = lambda r: sum(v * x0[j] for j, v in r)
    room = 12
    for _ in range(g.randint(2, 5)):
        k = min(room, g.choice([1, 2, 3, 3, 4, 5])); room -= k
        if k <= 0: break
        full = g.random() < 0.6; s = g.randrange(k) if full or g.random() < 0.8 else -1
        J = [var(0.0, 1.0, True, float(g.randint(-9, 9)), float(q == s)) for q in range(k)]; G.append(J)
        if k > 1:
            t = g.choice([1.0, 1.0, 1.0, 2.0, -1.0]); l, u = (1.0 if full else -inf), 1.0
            add([(j, t) for j in J], *((l * t, u * t) if t > 0 else (u * t, l * t)))
    nb = len(lo)
    def co(sc):
        r = float(g.randint(-4, 4)) * sc
        return r + g.choice([1, -1]) * g.choice([1e-7, 1e-6, 3e-6, 1e-5]) if g.random() < near else r
    for _ in range(g.randint(1, 4)):
        sc = g.choice([1.0, 1.0, 1.0, 1.0, 0.1, 1 / 3, 1000.0, 0.5]); near = g.choice([0, 0, 0, 0, 0.15]); k = g.random(); bad = (g.choice([-1, 1]) * sc if g.random() < 0.06 else 0.0)
        if k < 0.35 and len(G) >= 2:  # 直接の等式 2 組
            r = [(j, co(sc)) for q in g.sample(G, 2) for j in q]; v = val(r) + bad; add(r, v, v)
        elif k < 0.7 and len(G) >= 2:  # 中間列
            qs = g.sample(G, min(len(G), g.choice([2, 2, 3]))); D = [[(j, co(sc)) for j in q] for q in qs]; isint = sc in (1.0, 1000.0) and not near and g.random() < 0.8
            v = val(D[0]); I = var(-9000.0, 9000.0, isint, float(g.randint(-1, 1)) if g.random() < 0.3 else 0.0, v)
            for d in D:
                t = g.choice([1.0, 1.0, -1.0, 2.0, 0.3]); b = (val(d) - v) + (bad if d is D[-1] else 0.0); add([(j, a * t) for j, a in d] + [(I, -t)], b * t, b * t)
        elif k < 0.85:
            r = [(j, co(sc)) for q in g.sample(G, min(len(G), 2)) for j in q]; v = val(r) + g.choice([0.0, 0.0, sc, 0.5 * sc]) + bad
            if g.random() < 0.5: add(r, -inf, v)
            else: add([(j, -a) for j, a in r], -v, inf)
        else:
            r = [(j, co(sc)) for q in g.sample(G, min(len(G), g.randint(3, 4))) for j in q]; v = val(r) + bad; add(r, v, v)
    if g.random() < 0.3:  # 連続列 1 本
        y = var(0.0, 10.0, False, float(g.randint(-3, 3)), 0.0); r = [(j, float(g.randint(-3, 3))) for j in g.sample(range(nb), min(nb, 3))]; x0[y] = 2.0
        add(r + [(y, 1.0)], -inf, val(r) + 2.0 + g.randint(0, 3)); add([(y, 1.0)] + [(j, 1.0) for j in range(min(2, nb))], 1.0, inf)
    for _ in range(g.randint(0, 2)):
        r = [(j, float(g.randint(-3, 3))) for j in g.sample(range(nb), g.randint(1, nb))]; add(r, -inf, val(r) + g.randint(0, 2))
    return (lo, up, c, it, rows, rlo, rup), nb


def brute(lp, nb, tol):
    """全列挙。0-1 列の後ろの列 (中間列・連続列) は、行ごとに 1 本しか出ないので区間で決まる"""
    lo, up, c, it, rows, rlo, rup = lp; best = None; n = len(lo)
    R = [([(j, v) for j, v in r if j < nb], next(((j, v) for j, v in r if j >= nb), None), l, u) for r, l, u in zip(rows, rlo, rup)]
    for x in itertools.product((0, 1), repeat=nb):
        a = lo[nb:]; b = up[nb:]; ok = True
        for r, y, l, u in R:
            s = sum(v for j, v in r if x[j]); l1, u1 = l - s - tol, u - s + tol
            if y is None:
                if l1 > 0 or u1 < 0: ok = False; break
            else:
                j, k = y; p, q = (l1 / k, u1 / k) if k > 0 else (u1 / k, l1 / k); a[j - nb] = max(a[j - nb], p); b[j - nb] = min(b[j - nb], q)
        if not ok: continue
        z = sum(c[j] for j in range(nb) if x[j])
        for j in range(nb, n):
            p, q = a[j - nb], b[j - nb]
            if it[j]:
                import math
                p, q = math.ceil(p - 1e-6), math.floor(q + 1e-6)
            if p > q + 1e-12 + (0 if tol else 1e-11): ok = False; break
            z += c[j] * (p if c[j] > 0 else q)
        if ok and (best is None or z < best): best = z
    return best


if __name__ == "__main__":
    N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0; t0 = time.time(); cnt = {}
    for seed in range(st, st + N):
        lp, nb = gen(seed); s, z, x = ours(lp); B = [brute(lp, nb, t) for t in (1e-11 * 1000, 2e-6)]
        k = "解なし" if B[0] is None else "解あり"; cnt[k] = cnt.get(k, 0) + 1; cnt["境目"] = cnt.get("境目", 0) + (B[0] != B[1])
        ok = any((s == "infeasible") if b is None else (s == "optimal" and abs(z - b) <= 1e-4 * (1 + abs(b)) * (0.02 if B[0] == B[1] else 1)) for b in B)
        w = viol(lp, x) if x else None
        # 境目の問題: 解が許容の中で実行可能で、値が厳しい最適値と緩い最適値の間なら正しい
        ok = ok or (s == "optimal" and w[0] <= 2e-6 and B[1] is not None and z >= B[1] - 1e-6 * (1 + abs(B[1])) and (B[0] is None or z <= B[0] + 1e-6 * (1 + abs(B[0]))) and B[0] != B[1])
        if not ok or (w and w[0] > 2e-6):
            bad += 1
            if bad <= 8: print("seed", seed, "ours", s, z, "全列挙", B, "破れ", w)
    print("bad", bad, "of", N, cnt, "time %.1f" % (time.time() - t0))

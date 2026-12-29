"""幅 2〜7 の整数列を必ず含む小さい問題で、MIP の結果を全列挙と比べる (analysis/reform_20261229/5_intbin、試作 INTBIN の検査用)。

使い方: python3 scripts/mip_fuzz_intbin.py 件数 [開始シード]   (札は環境変数でそのまま渡す。例 ENOMOTO_MIP_INTBIN=1)
- 整数列 3〜6 本 (0-1 を混ぜ、下限は負もある)、連続列 0〜1 本。行は被覆・詰め込み・変数の上限 x <= u y・等式・範囲で、係数は小さい整数、大きい整数 (99 まで)、1/3・1/7 の倍数。
- 整数列の全部の組を numpy で並べ、連続列は区間で決める。右辺は決め打ちの点を通すものが 9 割。小数の係数の問題は許容 0 と 2e-6 の 2 つの値の間なら正しい。"""
import os, random, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import ours, viol
inf = float("inf")


def gen(seed):
    g = random.Random(seed); lo, up, it, x0, size = [], [], [], [], 1
    for _ in range(g.randint(3, 6)):
        w = 1 if g.random() < 0.25 and lo else g.randint(2, 7)
        if size * (w + 1) > 30000: break
        l = 0 if w == 1 or g.random() < 0.7 else g.randint(-4, 3); size *= w + 1; lo.append(float(l)); up.append(float(l + w)); it.append(True); x0.append(float(g.randint(l, l + w)))
    ni = len(lo); y = g.random() < 0.4
    if y: lo.append(0.0); up.append(float(g.randint(1, 9))); it.append(False); x0.append(g.choice([0.0, up[-1] / 2]))
    c = [float(g.randint(-20, 20)) for _ in lo]; rows, rlo, rup = [], [], []
    for _ in range(g.randint(1, 5)):
        k = g.random(); J = list(range(ni))
        if k < 0.2 and any(up[j] - lo[j] == 1 and lo[j] == 0 for j in J):
            b = g.choice([j for j in J if up[j] - lo[j] == 1 and lo[j] == 0]); x = g.choice([j for j in J if j != b]) if ni > 1 else b
            if x != b: rows.append([(x, 1.0), (b, -(up[x] - lo[x]))]); rlo.append(-inf); rup.append(lo[x]); x0[b] = 1.0
            continue
        sc, mx = g.choice([(1.0, 9), (1.0, 9), (1.0, 99), (1 / 3, 9), (1 / 7, 30)]); r = [(j, g.randint(1, mx) * sc * (1 if g.random() < 0.8 else -1)) for j in g.sample(J, g.randint(2, ni) if ni > 1 else 1)]
        if y and g.random() < 0.5: r.append((ni, float(g.choice([-3, -2, -1, 1, 2]))))
        rows.append(r); rlo.append(None); rup.append(None)
        q = g.random(); rlo[-1] = (q, g.randint(0, 6) * sc, g.random() < 0.1)
    for i, r in enumerate(rows):  # 決め打ちの点 (上の y の行で動くので最後に)
        if rlo[i] == -inf: continue
        q, s, off = rlo[i]; v = sum(a * x0[j] for j, a in r) + (s if off else 0.0); rlo[i], rup[i] = (-inf, v + s) if q < 0.45 else (v - s, inf) if q < 0.85 else (v, v) if q < 0.92 else (v - s, v + 1)
    return (lo, up, c, it, rows, rlo, rup), ni


def brute(lp, ni, tol):
    lo, up, c, it, rows, rlo, rup = lp; G = [q.ravel() for q in np.meshgrid(*[np.arange(l, u + 1) for l, u in zip(lo[:ni], up[:ni])], indexing="ij")]
    ok = np.ones(G[0].size, bool); a = np.full(G[0].size, lo[ni] if len(lo) > ni else 0.0); b = np.full(G[0].size, up[ni] if len(lo) > ni else 0.0)
    for r, l, u in zip(rows, rlo, rup):
        s = sum((v * G[j] for j, v in r if j < ni), np.zeros(G[0].size)); k = next((v for j, v in r if j >= ni), None); p, q = l - s - tol, u - s + tol
        if k is None: ok &= (p <= 0) & (q >= 0)
        else:
            if k < 0: p, q = q, p
            a = np.maximum(a, p / k); b = np.minimum(b, q / k)
    ok &= a <= b + 1e-11; z = sum((c[j] * G[j] for j in range(ni)), np.zeros(G[0].size))
    if len(lo) > ni: z = z + c[ni] * (a if c[ni] > 0 else b)
    return float(z[ok].min()) if ok.any() else None


if __name__ == "__main__":
    N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0; t0 = time.time(); cnt = {}
    for seed in range(st, st + N):
        lp, ni = gen(seed); s, z, x = ours(lp); B = [brute(lp, ni, t) for t in (1e-9, 2e-6)]; e = lambda v: 1e-6 * (1 + abs(v))
        k = "解なし" if B[0] is None else "解あり"; cnt[k] = cnt.get(k, 0) + 1; w = viol(lp, x) if x else None
        ok = any(s == "infeasible" if b is None else s == "optimal" and abs(z - b) <= e(b) for b in B) or (s == "optimal" and B[1] is not None and z >= B[1] - 2e-5 - e(B[1]) and (B[0] is None or z <= B[0] + e(B[0])))
        if not ok or (w and w[0] > 2e-6):
            bad += 1
            if bad <= 8: print("seed", seed, "ours", s, z, "全列挙", B, "破れ", w)
    print("bad", bad, "of", N, cnt, "time %.1f" % (time.time() - t0))

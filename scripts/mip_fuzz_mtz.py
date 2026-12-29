"""順番の式 (巡回・配送・段取り) を必ず含む乱数の小さい問題で、MIP の結果を HiGHS と比べる (analysis/reform_20261229/4_mtz、試作 MTZ の検査用)。

使い方: python3 scripts/mip_fuzz_mtz.py 件数 [開始シード]   (札は環境変数でそのまま渡す。例 ENOMOTO_MIP_MTZ=1)
- 節点 3〜11 個 (小さいと前処理だけで解けて分離まで届かないので、7 個以上が 7 割) (0 は始点。始点にも u を持たせることがある)。弧 (i, j) の 0-1 列と、u_i − u_j + M x_ij ≤ M − d の行。u は連続か整数、範囲は時間窓・荷重・段数。
- 次数の行は = 1・≤ 1・≤ 2・なしを混ぜる (次数のない側では部分巡回の総和の式は正しくない)。始点は出入り K 台。
- M はちょうど・緩い・大きい。≥ の向き、x = 0 で効く向き、逆向きの弧の項 (持ち上げた形)、台ごとに分けた 2 本の x、u の差のほかの連続列、u 自身の費用も混ぜる。
- 目的は弧の費用 (負もある)。比べ方は mip_fuzz_bigm と同じ (HiGHS 2 通りの解を元の行で確かめ、当方が破れている・劣る・誤って実行不能なら bad)。"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import highs, ours, viol
inf = float("inf")


def gen(seed):
    g = random.Random(seed); n = g.randint(3, 7) if g.random() < 0.3 else g.randint(7, 11); lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    def var(l, u, co, i): lo.append(l); up.append(u); c.append(co); it.append(i); return len(lo) - 1
    def add(r, l, u): rows.append(r); rlo.append(l); rup.append(u)
    kind = g.choice(["step", "load", "time"]); K = g.randint(1, 3); depot_u = g.random() < 0.3; iu = g.random() < 0.4
    q = [float(g.randint(1, 4)) if g.random() < 0.8 else round(g.uniform(0.3, 4), 1) for _ in range(n)]; Q = max(max(q), sum(q) * g.uniform(0.3, 1.0)); Q = float(int(Q) + 1) if iu else Q
    U = []
    for i in range(n):
        if i == 0 and not depot_u: U.append(None); continue
        if kind == "step": l, h = 1.0, float(n - 1)
        elif kind == "load": l, h = q[i], Q
        else: l = float(g.randint(0, 8)); h = l + g.randint(1, 12)
        U.append(var(l, h, g.choice([0.0, 0.0, 0.0, 0.1, 1.0]), iu))
    X = {}
    for i in range(n):
        for j in range(n):
            if i == j or g.random() < 0.1: continue
            for k in range(2 if g.random() < 0.1 else 1): X.setdefault((i, j), []).append(var(0.0, 1.0, float(g.randint(-3 if g.random() < 0.3 else 1, 12)), True))
    mk = g.choice(["tight", "tight", "loose", "big"])
    for (i, j), xs in X.items():
        if U[i] is None or U[j] is None or g.random() < 0.05: continue
        d = 1.0 if kind == "step" else q[j] if kind == "load" else float(g.randint(1, 5)); M = up[U[i]] - lo[U[j]] + d
        M = M * g.uniform(1.1, 5) if mk == "loose" else 1e4 if mk == "big" else M
        if M <= 0: continue
        a = g.choice([1.0, 1.0, 1.0, 2.0, 0.5]); r = [(U[i], a), (U[j], -a)]; b = a * (M - d)
        rev = X.get((j, i)); extra = 0.0
        if rev and g.random() < 0.15 and mk == "tight": extra = -g.uniform(0.1, 0.5) * d
        if g.random() < 0.1:
            # x の裏返し (z = 1 − x) で書いた形
            z = var(0.0, 1.0, 0.0, True); add([(z, 1.0)] + [(x, 1.0) for x in xs], 1.0, inf); r.append((z, -a * M)); b -= a * M
        else: r += [(x, a * M) for x in xs]
        if extra: r += [(x, a * extra) for x in rev]
        if g.random() < 0.1: r.append((var(0.0, float(g.randint(1, 3)), -0.5, False), a))  # 待ち・処理の長さ
        if g.random() < 0.3: add([(w, -v) for w, v in r], -b, inf)
        else: add(r, -inf, b)
    for i in range(n):
        for side in (0, 1):
            r = [(x, 1.0) for e, xs in X.items() if e[side] == i for x in xs]
            if not r: continue
            if i == 0: add(r, 1.0, float(K)); continue
            t = g.random()
            if t < 0.6: add(r, 1.0, 1.0)
            elif t < 0.8: add(r, -inf, 1.0)
            elif t < 0.9: add(r, g.choice([-inf, 1.0]), 2.0)
    if g.random() < 0.5: add([(x, 1.0) for xs in X.values() for x in xs], float(g.randint(1, n)), inf)
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    N, s0 = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = ref = inf_ = 0; t0 = time.time()
    for s in range(s0, s0 + N):
        lp = gen(s); st, z, x = ours(lp); best = None
        for strict in (False, True):
            hs, hz, hx = highs(lp, strict)
            if hx is not None:
                v, val = viol(lp, hx)
                if v <= 1e-6 and (best is None or val < best): best = val
        inf_ += st == "infeasible"; tol = 1e-5 * (1 + abs(best or 0)); why = None
        if x is not None:
            v, val = viol(lp, x)
            if v > 2e-6: why = f"破れ {v}"
            elif best is not None and val > best + tol: why = f"劣る {val} > {best}"
            elif best is None or val < best - tol: ref += 1
        elif best is not None: why = f"{st} だが {best} の解がある"
        if why: bad += 1; print("BAD seed", s, why, flush=True)
    print(f"件数 {N} (種 {s0}〜) bad {bad} ref_bad {ref} 実行不能 {inf_} {time.time() - t0:.0f}s")

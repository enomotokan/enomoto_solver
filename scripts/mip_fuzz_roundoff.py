"""係数が計算の丸めで末尾の桁だけずれたモデルの fuzz (0.1 * 3 と 0.3、1/3 * 3 と 1、0.7 + 0.1 と 0.8 など、普通の利用者のモデルで起きる形)。
使い方: python3 scripts/mip_fuzz_roundoff.py 件数 [開始シード] [形の文字 (既定は全部)]
係数・右辺が小さい整数の問題 A を作り、行ごとに半端な数を掛け、係数を別々の計算の仕方で作って末尾の桁をずらした問題 B を当方で解く。
数学的には同じ問題なので、正解は A を HiGHS で解いた値 (A は丸めの影響を受けない)。前処理の「許容つきで等しいと見て、打ち消しの残りを係数として
残す」型の誤りを狙う (2026-12-26 の VUBAGG の誤答、analysis/viagg_20261226)。
形: v = x <= y と Σ x <= M y、p = 平行な行 (不等式どうし・等式と不等式)、c = 平行な列・双子の列、d = 二項の等式 (鎖)、a = 集約の等式 z = Σ a x の代入で
打ち消し合う行、b = 同じ形の塊の繰り返し (畳み・対称性)、g = 普通の行。
n を足すと、数で計算した係数の残り ((0.1+0.2-0.3)*x など、数学では 0) を、行にない列の係数として混ぜる (|x| <= 1e5 の列だけ。N なら幅の広い列・上限のない列にも)。
1e5 を越える列の残りは TINYCOEF でも外さないことがあるので、N の食い違いは既知の限界 (analysis/viagg_20261226/tinyrow.md)"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mip_fuzz_bigm as fb  # noqa: E402
inf = float("inf")
SC = [0.1, 0.3, 1 / 3, 0.7, 0.01, 1 / 7, 1 / 15, 0.05, 1.1, 1e-3, 100.1]


def gen(seed, kinds="vpcdabg"):
    """整数の係数の問題 A"""
    g = random.Random(seed)
    lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []

    def var(l, u, cost, integ=True):
        lo.append(l); up.append(u); c.append(cost); it.append(integ)
        return len(lo) - 1

    def row(r, l, u):
        d = {}
        for j, a in r:
            d[j] = d.get(j, 0) + a
        r = [(j, a) for j, a in d.items() if a]
        if r:
            rows.append(r); rl.append(l); ru.append(u)

    def side(r, u):
        row(r, -inf, u) if g.random() < 0.6 else row([(j, -a) for j, a in r], -u, inf)
    base = [var(0, g.choice([1, 1, 1, 3, 10]), g.randint(-6, 6), g.random() < 0.8) for _ in range(g.randint(3, 6))]
    ks = [k for k in kinds if g.random() < 0.5] or [g.choice(kinds)]
    P = lambda k: g.sample(range(len(lo)), min(k, len(lo)))
    for k in ks:
        if k == "v":
            y = var(0, 1, g.randint(0, 9)); xs = [var(0, 1, g.randint(-6, 1)) for _ in range(g.randint(1, 4))]
            if g.random() < 0.5:
                for x in xs:
                    a = g.randint(1, 3); side([(x, a), (y, -a * g.choice([1, 1, 2]))], 0)
            else:
                w = [g.randint(1, 3) for _ in xs]; side(list(zip(xs, w)) + [(y, -sum(w))], 0)
            if g.random() < 0.6:
                side([(x, 1) for x in xs] + [(j, g.choice([-1, 1, 2])) for j in P(2)], g.randint(1, 4))
        elif k == "p":
            r = [(j, g.choice([-3, -2, -1, 1, 2, 3])) for j in P(g.randint(2, 4))]
            b = g.randint(-1, 6)
            for _ in range(g.randint(2, 3)):
                m = g.choice([1, 2, 3, -1, -2]); q = [(j, m * a) for j, a in r]; e = m * (b + g.choice([0, 0, 1]))
                t = g.random()
                if t < 0.2:
                    row(q, m * b, m * b)
                elif t < 0.7:
                    row(q, -inf, e)
                else:
                    row(q, -e - 6 * abs(m), inf)
        elif k == "c":
            js = P(2)
            for j in js:
                m = g.choice([1, 1, 2, 3]); n = var(0, g.choice([1, 1, 4]), c[j] * m + g.choice([0, 0, 1]), it[j])
                for r in rows:
                    for t, a in list(r):
                        if t == j:
                            r.append((n, a * m))
        elif k == "d":
            j = P(1)[0]
            for _ in range(g.randint(1, 3)):
                a = g.choice([1, 1, 1, 2]); n = var(0, 12 * a, g.randint(-3, 3), it[j]); s = g.choice([1, 3])
                row([(n, s), (j, -a * s)], 0, 0)
                side([(n, 2), (j, -2 * a)] + [(t, g.randint(1, 2)) for t in P(2) if t not in (n, j)], g.randint(0, 5))
                j = n
        elif k == "a":
            js = P(g.randint(2, 4)); w = [g.choice([1, 2, 3, -1]) for _ in js]
            z = var(-60, 60, g.randint(-2, 2), g.random() < 0.3)
            row([(z, 1)] + [(j, -a) for j, a in zip(js, w)], 0, 0)
            for _ in range(g.randint(1, 3)):
                m = g.choice([1, 2, 3]); drop = g.randint(1, len(js))
                side([(z, m)] + [(j, -m * a) for j, a in list(zip(js, w))[:drop]] + [(t, 1) for t in P(1)], g.randint(0, 6))
        elif k == "b":
            K, L = g.randint(2, 4), g.randint(2, 3); cs = [g.randint(-5, 5) for _ in range(L)]; w = [g.randint(1, 3) for _ in range(L)]
            B = [[var(0, 1, cs[i]) for i in range(L)] for _ in range(K)]; b, y = g.randint(1, sum(w)), None
            if g.random() < 0.6:
                y = var(0, K, g.randint(0, 5))
            for q in B:
                side(list(zip(q, w)), b)
                if g.random() < 0.3:
                    row([(q[0], 1), (q[1], -1)], -inf, 0)
            for i in range(L):
                side([(q[i], 1) for q in B] + ([(y, -1)] if y is not None else []), g.randint(0, K) if y is None else 0)
        else:
            for _ in range(g.randint(1, 3)):
                side([(j, g.choice([-4, -2, -1, 1, 2, 3, 5])) for j in P(g.randint(2, 5))], g.randint(0, 8))
    if g.random() < 0.5:
        # 上限を外す (1e9 か無限): 打ち消しの残りを列の幅で判定する所 (doubleton の `keep`) は、幅の広い列でだけ残しうる。元の幅は和の行で保つ
        w = [j for j in range(len(lo)) if lo[j] == 0 and g.random() < 0.6]
        if w:
            cap = sum(up[j] for j in w)
            for j in w:
                up[j] = g.choice([1e5, 1e9, inf])
            side([(j, 1) for j in w], min(cap, 30))
    if g.random() < 0.2:
        it[:] = [False] * len(it)
    return lo, up, c, it, rows, rl, ru


def residue(g):
    """数学では 0 の計算の残り"""
    while True:
        a, b = g.randint(1, 20) / 10, g.randint(1, 20) / 10
        t = g.choice([a + b - round(a + b, 1), a * b - round(a * b, 2), a * 3 - round(a * 3, 1)])
        if t:
            return t


def noisy(lp, seed, res=""):
    """同じ問題を、行ごとに半端な数を掛け、係数ごとに別の計算の仕方で書いたもの B"""
    g = random.Random(seed ^ 0x5EED)
    lo, up, c, it, rows, rl, ru = lp

    def mul(s, a):
        if abs(a) == inf or a == 0:
            return a
        t = g.randint(0, 5)
        if t == 0 and abs(a) <= 12:
            v = 0.0
            for _ in range(abs(int(a))):
                v += s
            return v if a > 0 else -v
        if t == 1:
            return a / (1 / s)
        if t == 2:
            return (s + a * s) - s
        if t == 3:
            return s * a / 3 * 3
        return s * a
    R, L, U = [], [], []
    for r, l, u in zip(rows, rl, ru):
        s = g.choice(SC) if g.random() < 0.8 else 1.0
        R.append([(j, mul(s, a)) for j, a in r]); L.append(mul(s, l)); U.append(L[-1] if l == u else mul(s, u))
        if res and g.random() < 0.5:
            js = [j for j in range(len(lo)) if j not in dict(r) and (res == "N" or max(abs(lo[j]), abs(up[j])) <= 1e5)]
            R[-1] += [(j, residue(g)) for j in g.sample(js, min(len(js), g.randint(1, 2)))]
    return lo, up, [float(v) for v in c], it, R, L, U


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    kinds = sys.argv[3] if len(sys.argv) > 3 else "vpcdabg"
    res = "N" if "N" in kinds else "n" if "n" in kinds else ""; kinds = kinds.replace("n", "").replace("N", "") or "vpcdabg"
    bad, t0, stats = 0, time.time(), {}
    for seed in range(start, start + N):
        A = gen(seed, kinds); B = noisy(A, seed, res)
        st, obj, _ = fb.highs(A)
        want = {"Optimal": "optimal", "Infeasible": "infeasible"}.get(st, st)
        if want not in ("optimal", "infeasible"):
            stats[want] = stats.get(want, 0) + 1
            continue
        stats[want] = stats.get(want, 0) + 1
        os_, oo, ox = fb.ours(B)
        ok = os_ == want and (want != "optimal" or (abs(oo - obj) <= 1e-5 * (1 + abs(obj)) and fb.viol(A, ox)[0] <= 1e-5))
        if not ok:
            # A の側も前処理なし・狭い許容で確かめ直す (参照の誤りを除く)
            s2, o2, _ = fb.highs(A, True)
            if s2 != st or (st == "Optimal" and abs(o2 - obj) > 1e-6 * (1 + abs(obj))):
                stats["ref"] = stats.get("ref", 0) + 1
                continue
            bad += 1
            oa = fb.ours(A)[:2]
            if bad <= 20:
                print("seed", seed, "want", want, obj, "ours", os_, oo, "viol", fb.viol(A, ox)[0] if ox else None, "ours on the integer form", oa, flush=True)
    print("bad", bad, "of", N, stats, "time %.1f" % (time.time() - t0))

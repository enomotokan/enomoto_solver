"""前処理の一般化の試作 (DUALAGG・INTPROBE の c・PAIRROW の g) が当たりやすい乱数の問題で、MIP の結果を HiGHS と比べる (analysis/genaudit_20270102)。

使い方: 切り替えを環境変数で渡して python3 scripts/mip_fuzz_genpre.py 件数 [開始シード]
- 0-1 列 y と、0-1 でない列 x (整数・連続、下限は負もある)。行は 3 種を必ず混ぜる:
  (a) x を y で抑える行 (上か下、ほかの列が混ざることもある)、(b) 一般の整数列の同じ部分 C に 0-1 列を足した行の組、(c) 場合分けで下限の出る行 (x ≥ u − M y と x ≥ v − M (1 − y))。
- 費用は 0 も多く選ぶ。決め打ちの点を通すものが 8 割。
切り替えが実際に当たった数を最後に出す (当たりのない検査は裏付けにならない)。比べ方は mip_fuzz_pairrow.py と同じ。"""
import os, random, re, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import highs, ours, viol
inf = float("inf")


def gen(seed):
    g = random.Random(seed); nb, nx = g.randint(2, 6), g.randint(2, 5); lo, up, c, it, x0 = [], [], [], [], []
    for _ in range(nb): lo.append(0.0); up.append(1.0); it.append(True); c.append(float(g.choice([0, 0, 1, 2, 5, -1, -3]))); x0.append(float(g.randint(0, 1)))
    for _ in range(nx):
        l = float(g.choice([0, 0, 0, -3, 2])); w = float(g.randint(1, 9)); k = g.random() < 0.55; lo.append(l); up.append(l + w if g.random() < 0.85 else inf); it.append(k)
        c.append(float(g.choice([0, 1, 2, 3, -1, -2]))if up[-1] < inf else float(g.randint(0, 3))); v = l + w * g.random(); x0.append(float(round(v)) if k else round(v, 2))
    n = nb + nx; rows, rlo, rup = [], [], []; val = lambda r: sum(a * x0[j] for j, a in r); ok = g.random() < 0.8
    def add(r, a, b):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        r = sorted((j, v) for j, v in d.items() if v); v = val(r)
        if not r: return
        if ok: a, b = (min(a, v) if a > -inf else a), (max(b, v) if b < inf else b)
        rows.append(r); rlo.append(a); rup.append(b)
    X = lambda: g.randrange(nb, n); Y = lambda: g.randrange(nb); D = lambda: float(g.choice([1, 2, 3, 5, 7, 10]))
    for _ in range(g.randint(1, 4)):
        x, y = X(), Y(); s = g.choice([1.0, 1.0, 2.0]); r = [(x, s), (y, -D())]
        if g.random() < 0.3: r.append((g.randrange(n), float(g.choice([1, -1]))))
        b = float(g.choice([0, 0, 0, 1, 3]))
        if g.random() < 0.7: add(r, -inf, b)
        else: add([(j, -v) if j == y else (j, v) for j, v in r], b, inf)
    for _ in range(g.randint(1, 2)):
        C = [(j, float(g.choice([1, -1, 1, 2]))) for j in g.sample(range(nb, n), min(nx, g.randint(1, 3)))]
        for _ in range(g.randint(2, 4)):
            t = g.choice([1.0, -1.0, 2.0]); r = C + [(Y(), float(g.randint(-9, 9))) for _ in range(g.randint(1, 2))]; v = val(r); r = [(j, a * t) for j, a in r]; e = float(g.randint(0, 3)); q = (v - e, v + e) if g.random() < 0.6 else ((-inf, v + e) if g.random() < 0.5 else (v - e, inf))
            add(r, min(q[0] * t, q[1] * t), max(q[0] * t, q[1] * t))
    for _ in range(g.randint(0, 2)):
        x, y = X(), Y(); M, u, v = D() + 2, D(), D(); add([(x, 1.0), (y, M)], u, inf); add([(x, 1.0), (y, -M)], v - M, inf)
    for _ in range(g.randint(0, 2)):
        r = [(j, float(g.choice([1, 2, -1, 3]))) for j in g.sample(range(n), min(n, g.randint(2, 4)))]; v = val(r); add(r, -inf if g.random() < 0.5 else v - g.randint(0, 2), v + g.randint(0, 2))
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0; os.environ["ENOMOTO_MIP_LOG"] = "1"; bad = ref = 0; t0 = time.time(); st = {}; hit = {}
    tmp = tempfile.TemporaryFile(mode="w+b"); old = os.dup(2); os.dup2(tmp.fileno(), 2); cap = {"DUALAGG 式": rb"DUALAGG: [1-9]\d* columns", "DUALAGG 固定": rb"DUALAGG: \d+ columns written by a binary, [1-9]", "INTPROBE": rb"INTPROBE a: [^\n]*tightened [1-9]", "PAIRROW": rb"PAIRROW: [^\n]*(equivalences [1-9]|fixings [1-9]|pairs [1-9])"}
    for seed in range(start, start + N):
        lp = gen(seed); H = [highs(lp)]; tmp.seek(0); tmp.truncate(); s, o, x = ours(lp); tmp.seek(0); log = tmp.read(); tmp.seek(0); tmp.truncate()
        for k, e in cap.items(): hit[k] = hit.get(k, 0) + bool(re.search(e, log))
        f = lambda h: {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h[0], h[0]); st[f(H[0])] = st.get(f(H[0]), 0) + 1; agree = lambda h: f(h) == s and (s != "optimal" or abs(h[1] - o) <= 1e-6 * (1 + abs(h[1]))); w = viol(lp, x) if x else None
        if agree(H[0]) and (w is None or w[0] <= 1e-6): continue
        H.append(highs(lp, True)); best = min((v[1] for v in (viol(lp, h[2]) for h in H if h[2]) if v[0] <= 1e-6), default=None)
        if agree(H[1]) and (w is None or w[0] <= 1e-6): continue
        if (w and w[0] > 1e-6) or (best is not None and (s != "optimal" or w[1] > best + 1e-6 * (1 + abs(best)))): bad += 1; print("bad seed", seed, [(h[0], h[1]) for h in H], "ours", s, o, "viol", w)
        else: ref += 1; print("ref seed", seed, [(h[0], h[1]) for h in H], "ours", s, o, "viol", w)
    os.dup2(old, 2); print("bad", bad, "of", N, st, "ref", ref, "当たり", hit, "%.1fs" % (time.time() - t0))

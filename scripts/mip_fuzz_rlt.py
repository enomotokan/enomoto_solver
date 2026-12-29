"""行に隠れた積 w ~ x y (x は 0-1) を必ず含む小さい問題で、MIP の結果を HiGHS と比べる (analysis/rltproto_20261229、試作 RLT の検査用)。

使い方: ENOMOTO_MIP_RLT=1 python3 scripts/mip_fuzz_rlt.py 件数 [開始シード]
- 0-1 の列 x (同じ組に Σx = 1・Σx ≤ 1 が付くことがある)、y (0-1・整数・連続、下限は 0 か負か小数) を作り、対の一部に w を置く:
  両側の大 M (等式の積)・下だけ・上だけ・ゆるい M・x が条件の含意と 2 列の行の組・係数つきの w。
- y のナップサック・割り当て・覆いの行 (掛け算の元になる) と、w をまとめる行・目的を入れる。右辺は決め打ちの点を通すものが大半で、少しは実行不能になる。
- 当方の解が破れている、確かめた HiGHS の解のどれかより悪い、解があるのに実行不能と言った、のどれかなら誤り (bad)。
最後に、根で RLT の候補が出た問題の数と、LP に入った RLT のカットの本数を出す (RLT が働いていることの確かめ)。"""
import os, random, re, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["ENOMOTO_MIP_LOG"] = "1"
from mip_fuzz_bigm import ours, viol, highs
inf = float("inf")


def gen(seed):
    g = random.Random(seed); lo, up, c, it, x0, rows, rlo, rup = [], [], [], [], [], [], [], []
    def var(l, u, i, co, v): lo.append(l); up.append(u); it.append(i); c.append(co); x0.append(v); return len(lo) - 1
    def add(r, l, u):
        d = {}
        for j, v in r: d[j] = d.get(j, 0.0) + v
        r = [(j, v) for j, v in d.items() if v != 0.0]
        if r:
            if g.random() < 0.3: r, l, u = [(j, -v) for j, v in r], -u, -l
            rows.append(r); rlo.append(l); rup.append(u)
    val = lambda r: sum(v * x0[j] for j, v in r)
    sgn = g.choice([1, 1, -1]); big = g.random() < 0.8; nx, ny = (g.randint(6, 12), g.randint(6, 12)) if big else (g.randint(3, 6), g.randint(3, 6)); X = []
    pick = g.randrange(nx); grp = g.random()
    for i in range(nx): X.append(var(0.0, 1.0, True, float(g.randint(-3, 12)), float(i == pick) if grp < 0.5 else float(g.random() < 0.5)))
    if grp < 0.5: add([(j, 1.0) for j in X], 1.0 if grp < 0.25 else -inf, 1.0)
    Y = []; kind = g.choice(["bin", "bin", "int", "cont", "mix"])
    for i in range(ny):
        k = g.choice(["bin", "int", "cont"]) if kind == "mix" else kind
        if k == "bin": Y.append(var(0.0, 1.0, True, float(g.randint(-9, 4)), float(g.random() < 0.5)))
        else:
            l = g.choice([0.0, 0.0, -2.0, 1.0] + ([0.5, -1.25] if k == "cont" else [])); u = l + g.choice([1.0, 3.0, 5.0, 7.0]); v = l + g.randint(0, int(u - l))
            Y.append(var(l, u, k == "int", float(g.randint(-9, 4)), v))
    W = []; dens = g.uniform(0.3, 0.9)
    for x in X:
        for y in Y:
            if g.random() > dens: continue
            l, u = lo[y], up[y]; q = g.choice([1.0, 1.0, 1.0, 2.0, 0.5, 3.7]); pr = x0[x] * x0[y]; loose = g.choice([0.0, 0.0, 0.0, 1.0, 4.0]); shape = g.choice(["eq", "eq", "under", "over"])
            wl, wu = min(0.0, l) * q, max(0.0, u) * q
            w = var(wl - loose, wu + loose, False, float(g.randint(1, 8)) * sgn * g.choice([0, 1, 1]), q * pr); W.append((w, x, y))
            if shape != "over":  # w ≥ q x y
                add([(w, 1.0), (y, -q), (x, -q * u - loose)], -q * u - loose, inf); add([(w, 1.0), (x, -q * l)], -loose * (g.random() < 0.3), inf)
            if shape != "under":  # w ≤ q x y
                add([(w, 1.0), (x, -q * u)], -inf, loose * (g.random() < 0.3)); add([(w, 1.0), (y, -q), (x, -q * l + loose)], -inf, -q * l + loose)
    for _ in range(g.randint(2, 6)):  # y の行 (掛け算の元)
        J = g.sample(Y, g.randint(2, len(Y))); r = [(j, float(g.randint(1, 6)) if g.random() < 0.85 else -float(g.randint(1, 4))) for j in J]; v = val(r); k = g.random()
        if k < 0.6: add(r, -inf, v + g.choice([0, 0, 0.5, 1, 3]))
        elif k < 0.8: add(r, v - g.choice([0, 1, 2]), inf)
        else: add(r, v, v)
    for _ in range(g.randint(0, 3)):  # w をまとめる行
        if len(W) < 2: break
        k = g.random(); k0 = g.choice(X) if k < 0.4 else g.choice(Y); J = [q for q in W if k0 in q[1:]] if k < 0.8 else g.sample(W, g.randint(2, min(6, len(W))))
        if not J: continue
        r = [(q[0], float(g.randint(1, 4))) for q in J]; v = val(r); u = v + g.choice([0, 0.5, 2, 5])
        if g.random() < 0.06: u = v - g.choice([1, 3])
        if g.random() < 0.5: r.append((g.choice(X), -float(g.randint(1, 9)))); u += r[-1][1] * x0[r[-1][0]] + 1
        add(r, -inf, u)
    if g.random() < 0.3:
        J = [(j, 1.0) for j in X]; add(J, max(1.0, val(J)), inf) if grp >= 0.5 else None
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0; ref = 0; t0 = time.time(); cnt = {}; nr = nc = nd = 0
    f = tempfile.TemporaryFile(); keep = os.dup(2); keep1 = os.dup(1); null = os.open(os.devnull, os.O_WRONLY)
    for seed in range(st, st + N):
        lp = gen(seed); f.seek(0); f.truncate(); sys.stdout.flush(); os.dup2(f.fileno(), 2); os.dup2(null, 1)
        try: s, z, x = ours(lp)
        finally: sys.stdout.flush(); os.dup2(keep, 2); os.dup2(keep1, 1)
        f.seek(0); log = f.read().decode(errors="replace")
        nd += "MIP: RLT: detect" in log; k = sum(int(q) for q in re.findall(r"^SEPLEARN \S+.* root rlt .*? chosen (\d+)", log, re.M)); nc += k; nr += k > 0
        hs = [highs(lp, q) for q in (False, True)]; good = [v[1] for v in (viol(lp, q[2]) for q in hs if q[2]) if v[0] <= 1e-6]; b = min(good) if good else None
        w = viol(lp, x) if x else None; z = w[1] if w else z; key = f"{s}"; cnt[key] = cnt.get(key, 0) + 1
        if s == "optimal": ng = w[0] > 2e-6 or (b is not None and z > b + 1e-5 * (1 + abs(b))); ref += b is None or z < b - 1e-5 * (1 + abs(b))
        elif s == "infeasible": ng = b is not None
        else: ng = True
        if ng:
            bad += 1
            if bad <= 8: print("seed", seed, "ours", s, z, "HiGHS", [q[:2] for q in hs], "破れ", w, "RLT", k, flush=True)
    print("bad", bad, "of", N, cnt, "HiGHS が劣る", ref, "| 検出", nd, "RLT のカットが入った問題", nr, "本数", nc, "time %.1f" % (time.time() - t0))

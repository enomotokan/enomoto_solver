"""罰金の列 (`ENOMOTO_MIP_PENTIER`) を必ず含む乱数の MIP で HiGHS と最適値を突き合わせ、返った解を元の行で確かめる:
    ENOMOTO_MIP_PENTIER=1tlfrx python3 fuzz.py 件数 [開始seed]
割り当て・被覆・容量の行に、連続・一般整数・0-1 の罰金の列を 1〜4 段の費用で足す (1 行だけの等式の過不足の列、余裕の大きい予算の行も混ぜる)。
印は環境変数で渡す。試しが走った問題の数 (ログの PENTIER の行) も出すので、素通りの「合格」を見分けられる。"""
import os, random, re, sys, tempfile, time
import highspy
from enomoto_solver import benchmark_highs as bh
from pathlib import Path
inf = float("inf")


def gen(seed):
    g = random.Random(seed); lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []
    def var(l, u, cost, i): lo.append(l); up.append(u); c.append(cost); it.append(i); return len(lo) - 1
    def row(r, l, u): rows.append(r); rl.append(l); ru.append(u)
    tiers = sorted(g.sample([20, 50, 200, 1000, 10000], g.randint(1, 4)))
    def pen(big=30.0):
        k = g.choice("cib"); return var(0.0, 1.0 if k == "b" else g.choice([big, inf]) if k == "c" else big, float(g.choice(tiers)), k != "c")
    a, b = g.randint(4, 12), g.randint(2, 5)
    x = [[var(0.0, 1.0, float(g.randint(0, 15)), True) for _ in range(b)] for _ in range(a)]
    w = [g.randint(1, 9) for _ in range(a)]
    for i in range(a):  # 割り当て (罰金 = 未割り当て。等式なら 1 行だけの等式の列)
        r = [(j, 1.0) for j in x[i]]
        if g.random() < .7: r.append((pen(), 1.0))
        row(r, 1.0, 1.0 if g.random() < .5 else inf)
    for k in range(b):  # 容量 (罰金 = 超過)
        r = [(x[i][k], float(w[i])) for i in range(a)]
        if g.random() < .8: r.append((pen(), -float(g.choice([1, 1, 5]))))
        row(r, -inf, float(max(1, int(sum(w) / b * g.uniform(.6, 1.2)))))
    for _ in range(g.randint(0, 4)):  # 被覆 (同じ罰金の列が 2 行に出ることもある)
        S = g.sample([j for r in x for j in r], min(a * b, g.randint(2, 6))); p = pen()
        row([(j, 1.0) for j in S] + [(p, 1.0)], float(g.randint(1, 3)), inf)
        if g.random() < .4: row([(j, 1.0) for j in g.sample(S, 2)] + [(p, 1.0)], 1.0, inf)
    if g.random() < .3: row([(j, c[j]) for j in range(len(lo)) if c[j]], -inf, 1e6)
    return lo, up, c, it, rows, rl, ru


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = fired = hits = pf = ph = 0; st = {}; t0 = time.time()
os.environ["ENOMOTO_MIP_LOG"] = "1"; os.environ.setdefault("ENOMOTO_MIP_REL_GAP", "1e-9"); th = int(os.environ.get("FUZZ_THREADS", "1")); log = tempfile.TemporaryFile(); err = os.dup(2)
with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, "p.mps")
    for s in range(start, start + N):
        lo, up, c, it, rows, rl, ru = gen(s); K = highspy.kHighsInf; q = lambda v: max(-K, min(K, v))
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("threads", 1)
        for j in range(len(lo)):
            h.addVar(lo[j], q(up[j])); h.changeColCost(j, c[j])
            if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
        for r, l, u in zip(rows, rl, ru): h.addRow(q(l), q(u), len(r), [j for j, _ in r], [v for _, v in r])
        h.writeModel(f); h.run(); hs = h.modelStatusToString(h.getModelStatus()).lower(); ho = h.getInfo().objective_function_value
        ts = time.time(); log.seek(0); log.truncate(); os.dup2(log.fileno(), 2)
        try: r = bh._read_our_model(Path(f))[0].solve(None, False, 60.0, None, None, th)
        finally: os.dup2(err, 2)
        log.seek(0); t = log.read().decode(errors="replace"); m = re.findall(r"PENTIER: .*?trials (\d+) hits (\d+)", t)
        mp = re.findall(r"PENTIER P: .*?trials (\d+) hits (\d+)", t); pf += any(int(n) for n, _ in mp); ph += any(int(k) for _, k in mp)
        fired += any(int(n) for n, _ in m); hits += any(int(k) for _, k in m); st[hs] = st.get(hs, 0) + 1; why = []
        if r["status"] != hs or hs == "optimal" and abs(ho - r["objective"]) > 1e-6 * (1 + abs(ho)): why.append("答え")
        if r["x"] is not None:
            y = r["x"]; e = 1e-5
            if any(not lo[j] - e <= y[j] <= up[j] + e or it[j] and abs(y[j] - round(y[j])) > e for j in range(len(lo))): why.append("境界・整数")
            if any(not l - e * max(1, abs(l) if l > -inf else 1) <= sum(v * y[j] for j, v in w) <= u + e * max(1, abs(u) if u < inf else 1) for w, l, u in zip(rows, rl, ru)): why.append("行")
        if (w1 := r.get('time') or time.time() - ts) > 5: print('遅い seed', s, '%.1f 秒' % w1, r['status'], flush=True)
        if why: bad += 1; print("seed", s, why, "highs", hs, ho, "ours", r["status"], r["objective"], flush=True)
print("bad", bad, "of", N, st, "試しが走った", fired, "良くなった", hits, "部品 p: 走った", pf, "良くなった", ph, "time %.1f" % (time.time() - t0))

"""Dom-1 の確かめ (親 HEAD5 経由の依頼、12-08): 対称性があり再スタートの起きる問題で、HiGHS と最適値を突き合わせる
(python analysis/knowstore_20261208/fuzz_symrestart.py 問題数 [開始seed])。

問題は scripts/mip_fuzz_symmetric.py と同じ型 (同じ機械への仕事の割り当て) で、大きさの倍率を種ごとに 1〜3 から選ぶ。
加えて、支配の縮約 (双対の固定・DOMCOL・同一の列) が再スタートの前処理で当たりやすいよう、
- 一部の問題では、重さ・利益の同じ仕事を作る (仕事の入れ替えの対称性も足す)。
- 利益を重さと相関させ、容量を重さの和の 3〜7 割 (を機械の数で割ったもの) にする (根で閉じにくく、木・再スタートまで届く)。
- 一部の問題では、容量が 2 倍 (再スタートで容量の行が効かなくなりやすい)。
- 一部の問題では、機械ごとの固定費の 0-1 列 (使えば費用) を足す (機械の入れ替えで一緒に動く列)。
- 一部の問題 (35%) はビンパッキング (割り当ての列の費用 0、全部を割り当て、機械を開ける費用 1)、一部では仕事の利益を 0 にする。
  費用の同点の支配 (費用 0 の列の双対の固定、同じ費用の列の DOMCOL・同一の列) は、全部の最適解を残す縮約ではなく代表を選ぶ縮約なので、
  動的な orbitope の代表の選び方と食い違いうる (README 8 節)。
再スタートを早める設定は環境変数で外から渡す (fuzz_symrestart.sh)。再スタートの数は診断 `ENOMOTO_MIP_KNOWSCOPE=1` の
`KNOWSCOPE` の行の `restarts` を標準エラーから読んで数える。"""
import os, random, re, sys, tempfile, time, highspy
from enomoto_solver import Model

inf = float('inf')


def gen(seed):
    g = random.Random(seed)
    scale = g.randint(2, 5)
    ni = g.randint(2, 8) * scale
    nm = g.randint(2, 4) + (scale - 1)
    w = [g.randint(5, 40) for _ in range(ni)]
    # 利益を重さと相関させる (根の LP で閉じにくく、木と再スタートまで届く問題にする)
    p = [wi + g.randint(0, 6) for wi in w]
    if g.random() < 0.4:
        # 重さ・利益の同じ仕事の組
        for i in range(1, ni):
            if g.random() < 0.4:
                k = g.randrange(i)
                w[i], p[i] = w[k], p[k]
    big = g.random() < 0.3
    cap = [max(5, int(sum(w) * g.uniform(0.3, 0.7) / nm * (2 if big else 1)))] * nm
    if g.random() < 0.2:
        cap[g.randrange(nm)] += g.randint(1, 5)
    use_load = g.random() < 0.4
    use_open = g.random() < 0.4
    exact = g.random() < 0.5
    # 費用が同点の支配 (双対の固定の費用 0 の列・DOMCOL の同じ費用の組) を起こす型:
    # binpack (割り当ての列の費用 0、全部の仕事を割り当て、機械を開けると費用 1。機械の入れ替えで費用がそろう) と、一部の仕事の利益 0
    binpack = g.random() < 0.35
    if binpack:
        use_open = True; exact = True
        p = [0] * ni
    elif g.random() < 0.3:
        p = [0 if g.random() < 0.4 else pi for pi in p]
    lo, up, c, it = [], [], [], []
    xid = {}
    for i in range(ni):
        for m in range(nm):
            xid[i, m] = len(lo)
            lo.append(0.0); up.append(1.0); c.append(-float(p[i])); it.append(True)
    yid = {}
    if use_load:
        for m in range(nm):
            yid[m] = len(lo)
            lo.append(0.0); up.append(inf); c.append(0.1); it.append(False)
    zid = {}
    if use_open:
        fc = 1.0 if binpack else float(g.randint(1, 15))
        for m in range(nm):
            zid[m] = len(lo)
            lo.append(0.0); up.append(1.0); c.append(fc); it.append(True)
    rows, rlo, rup = [], [], []
    for i in range(ni):
        rows.append([(xid[i, m], 1.0) for m in range(nm)])
        rlo.append(1.0 if exact else -inf); rup.append(1.0)
    for m in range(nm):
        r = [(xid[i, m], float(w[i])) for i in range(ni)]
        if use_open:
            r = r + [(zid[m], -float(cap[m]))]
            capm = 0.0
        else:
            capm = float(cap[m])
        if use_load:
            rows.append(r + [(yid[m], -1.0)] if not use_open else [(xid[i, m], float(w[i])) for i in range(ni)] + [(yid[m], -1.0)]); rlo.append(0.0); rup.append(0.0)
            rows.append([(yid[m], 1.0)] + ([(zid[m], -float(cap[m]))] if use_open else [])); rlo.append(-inf); rup.append(capm)
        else:
            rows.append(r); rlo.append(-inf); rup.append(capm)
    if g.random() < 0.5:
        for _ in range(g.randint(1, 3)):
            a, b = g.sample(range(ni), 2) if ni >= 2 else (0, 0)
            if a != b:
                for m in range(nm):
                    rows.append([(xid[a, m], 1.0), (xid[b, m], 1.0)]); rlo.append(-inf); rup.append(1.0)
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    # 標準エラー (Rust の eprintln) を一時ファイルへ回して、KNOWSCOPE の restarts を読む
    sys.stderr.flush()
    fd = os.dup(2)
    with tempfile.TemporaryFile(mode='w+') as f:
        os.dup2(f.fileno(), 2)
        try:
            s = M.solve(mip_rel_gap=1e-9, log=False, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
        finally:
            os.dup2(fd, 2); os.close(fd)
        f.seek(0)
        txt = f.read()
    m = re.findall(r'"restarts": \[(\d+), (\d+)\]', txt)
    rs = sum(int(a) for a, _ in m)
    for d in re.findall(r'"dom_restart": \{([^}]*)\}', txt):
        v = dict((k, int(x)) for k, x in re.findall(r'"(\w+)": (\d+)', d))
        for k, key in enumerate(("domcol", "domcol_sym", "dualfix", "dualfix_sym", "orb_rows_partial", "orb_rows_full", "tie_sym", "orb_rows_partial_tie", "guard_domcol", "guard_dualfix")):
            DOM[k] += v.get(key, 0)
        DOMP[0] += v.get("domcol_sym", 0) > 0 or v.get("dualfix_sym", 0) > 0
        DOMP[1] += v.get("orb_rows_partial", 0) > 0
        DOMP[2] += v.get("orb_rows_partial_tie", 0) > 0
    return s.status, s.objective, rs, s.nodes


DOM = [0] * 10; DOMP = [0, 0, 0]
N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time(); nrs = 0; with_rs = 0; with_nodes = 0
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo, rs, nd = ours(lp)
    nrs += rs; with_rs += rs > 0; with_nodes += nd > 0
    hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    ok = (hmap == os_) and (hmap != 'optimal' or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, "restarts", rs, flush=True)
    elif os.environ.get("FUZZ_SHOW_DOM") and rs:
        print("seed", seed, "restarts", rs, "dom", DOM, flush=True)
print("bad", bad, "of", N, "with nodes", with_nodes, "with restarts", with_rs, "restarts", nrs,
      "dom at restarts (domcol, on sym, dualfix, on sym, orbitope rows partial, full, tie on sym, orbitope rows partial by ties, DOMSYM dropped domcol, dualfix)", DOM,
      "problems with dom on sym", DOMP[0], "with partial orbitope rows", DOMP[1], "with partial orbitope rows by ties", DOMP[2], "time %.1f" % (time.time() - t0))

"""合同式・「等式から整数と分かる連続の列」を多めにした乱数の小さい MIP。xf.py H|A|B|B2|B2C <e|c|w|n|m|i> <種の始め> <数> <スレッド> <出力.jsonl>  1 問 1 行で状態・値・解を書く。
H は HiGHS (1T、ギャップ 0)。同じ種はどの版でも同じ MPS (値は repr で書くので丸めなし)。比べるのは xfdiff.py。
型 n・m = c・w と同じ種・同じ式で、境界のずれだけを混ぜない物 (行の分母の丸めは残る)。
型 e = preswap_20270102/fuzz_eqact.py と同じ作り (種 1513 が見つかった誤答)。c = 整数の等式で連続の列が整数と決まり、係数に公約数があって合同式が出る。境界と右辺には
整数から丸めの分だけずれた値も混ぜる。w = c の値を 1e4〜1e9 に大きくした物。c・w は決めた点を必ず通す (1 割は等式の右辺をずらすので、解なしもある)。"""
import json, math, os, sys, tempfile, time
import numpy as np
INF = float("inf")
def gen_e(sd):
    g = np.random.default_rng(sd); ng = int(g.integers(1, 5)); sz = g.integers(2, 6, ng); nb = int(sz.sum()); ex = int(g.integers(0, 4)); nc = int(g.integers(1, 4)); ni = int(g.integers(0, 3)); n = nb + ex + nc + ni; R = []; st = np.cumsum([0, *sz])
    for k in range(ng): r = np.zeros(n); r[st[k]:st[k + 1]] = 1; R.append((r, 1, 1))
    if g.random() < .4: r = np.zeros(n); r[g.choice(nb, min(nb, 3), False)] = 1; R.append((r, 1, 1))
    den = g.choice([1, 1, 3, 7])
    for _ in range(int(g.integers(2, 7))):
        r = np.zeros(n); kind = g.integers(3)
        if kind == 0: k = g.integers(ng); r[nb + ex + g.integers(nc)] = 1; r[st[k]:st[k + 1]] = -g.integers(-3, 20, sz[k]) / den; R.append((r, 0 if g.random() < .7 else float(g.integers(-5, 6)), INF))
        elif kind == 1: r[:nb] = g.integers(0, 12, nb) * (g.random(nb) < .7); r[nb:] = g.integers(-4, 5, n - nb) * (g.random(n - nb) < .5); R.append((r / den, -INF, float(r[:nb].sum()) / max(1, sz.mean()) * g.uniform(.6, 1.6) / den))
        else: r = g.integers(-6, 7, n) * (g.random(n) < .5); a = float(g.integers(-8, 9)); R.append((r.astype(float), a - float(g.integers(0, 6)), a) if g.random() < .5 else (r.astype(float), a - 6, INF))
    c = g.integers(-5, 9, n).astype(float); cont = slice(nb + ex, nb + ex + nc); ub = np.ones(n); lb = np.zeros(n); ub[cont] = np.where(g.random(nc) < .5, INF, g.integers(1, 30, nc)); lb[cont] = np.where(g.random(nc) < .3, -INF, 0); c[cont] = np.abs(c[cont]) + 1; lb[cont] = np.where(g.random(nc) < .5, lb[cont], -20); ub[nb + ex + nc:] = g.integers(1, 8, ni)
    I = np.ones(n, bool); I[cont] = False
    return R, c, lb, ub, I
def gen_c(sd, big, clean=False):
    g = np.random.default_rng([sd, 77 + big]); nb, ni, nc = int(g.integers(3, 12)), int(g.integers(1, 6)), int(g.integers(1, 5)); n = nb + ni + nc; I = np.ones(n, bool); I[nb + ni:] = False
    M = float(10 ** g.integers(4, 10)) if big else 1.0; off = np.round(g.uniform(-1, 1) * M) if big else 0.0
    lb = np.zeros(n); ub = np.ones(n); w = g.integers(1, 21, ni); lb[nb:nb + ni] = g.integers(-15, 6, ni); ub[nb:nb + ni] = lb[nb:nb + ni] + w; x = np.array([float(g.integers(int(a), int(b) + 1)) for a, b in zip(lb[:nb + ni], ub[:nb + ni])] + [0.0] * nc); R = []
    cov = lambda v: v if clean else v * (1 + g.choice([0, 0, 1, -1, 2, -2, 3]) * 2.0 ** -52) + g.choice([0, 0, 0, 1, -1]) * (2.3e-8 if not big else 0)  # noqa: E731
    for k in range(nc):  # s y = b − q Σ a x − (前の y の整数倍): y は整数と決まり、q で割った余りも決まる
        j = nb + ni + k; q = int(g.choice([1, 2, 3, 4, 5, 6, 8, 10, 11, 12])); r = np.zeros(n); S = g.random(nb + ni) < .6; r[:nb + ni] = np.where(S, q * g.integers(-4, 5, nb + ni), 0)
        if k and g.random() < .6: r[nb + ni + g.integers(k)] = q * g.integers(1, 4) * g.choice([-1, 1])
        t = float(g.integers(-12, 13)) + off; s = float(g.choice([1, -1])); r[j] = s; act = float(r @ x); b = act + s * t; x[j] = t; R.append([r, b, b])
        u = g.random(); lb[j] = -INF if u < .35 else cov(t - float(g.integers(0, 2 * q + 6))); u = g.random(); ub[j] = INF if u < .35 else cov(t + float(g.integers(0, 2 * q + 6)))
        lb[j] = min(lb[j], t); ub[j] = max(ub[j], t)
    for _ in range(int(g.integers(2, 7))):  # 分母 den の不等式。y の境界がここから伝播で出て、整数から丸めの分だけずれる
        den = float(g.choice([1, 3, 6, 7, 9, 10, 49])); r = g.integers(-6, 10, n) * (g.random(n) < .5); r[nb + ni:] = np.where(g.random(nc) < .6, g.integers(-3, 4, nc), 0); a = float(r.astype(float) @ x) / den; sl = float(g.choice([0, 0, 1, 2, 5, 9])) / den; r = r / den
        R.append([r, -INF, a + sl] if g.random() < .7 else [r, a - sl, INF] if g.random() < .7 else [r, a - sl, a + float(g.integers(1, 9)) / den])
    if g.random() < .5: r = np.zeros(n); S = g.choice(nb, min(nb, int(g.integers(2, 6))), False); r[S] = 1; R.append([r, float(x[S].sum()), float(x[S].sum())])
    if g.random() < .1: k = int(g.integers(nc)); R[k][1] = R[k][2] = R[k][1] + float(g.integers(1, 6))
    c = g.integers(-6, 9, n).astype(float); c[nb + ni:] = g.integers(1, 5, nc) * g.choice([-1, 1], nc)
    return [tuple(r) for r in R], c, lb, ub, I
def gen_i(sd):  # 型 i = preswap_20270102/ii.py の gen (PRESWAP の狙った型。比が 1 からわずかにずれた等式で決まる、値 1e5 級の連続列)
    global II
    if "II" not in globals(): p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../preswap_20270102/ii.py"); s = open(p).read(); II = {"random": __import__("random")}; exec(s[s.index("def gen("):s.index("def viol(")], II)
    R, c, lo, up, I = II["gen"](sd); return [(a, -INF if l < -1e29 else l, INF if u > 1e29 else u) for a, l, u in R], c, lo, up, I
def gen(t, sd): return gen_i(sd) if t == "i" else gen_e(sd) if t == "e" else gen_c(sd, t in "wm", t in "nm")
def mps(P):
    R, c, lb, ub, I = P; n = len(c); o = ["NAME x", "ROWS", " N obj"]; f = lambda v: repr(float(v))  # noqa: E731
    o += [f" {'E' if a == b else 'L' if b < INF else 'G'} r{i}" for i, (_, a, b) in enumerate(R)] + ["COLUMNS"]
    for j in range(n):
        if I[j]: o.append(f" M{j} 'MARKER' 'INTORG'")
        o.append(f" x{j} obj {f(c[j])}"); o += [f" x{j} r{i} {f(r[j])}" for i, (r, _, _) in enumerate(R) if r[j] != 0]
        if I[j]: o.append(f" N{j} 'MARKER' 'INTEND'")
    o += ["RHS"] + [f" rhs r{i} {f(b if b < INF else a)}" for i, (_, a, b) in enumerate(R)] + ["RANGES"] + [f" rg r{i} {f(b - a)}" for i, (_, a, b) in enumerate(R) if a != b and a > -INF and b < INF] + ["BOUNDS"]
    for j in range(n): o += [f" MI bnd x{j}" if lb[j] == -INF else f" LO bnd x{j} {f(lb[j])}", f" PL bnd x{j}" if ub[j] == INF else f" UP bnd x{j} {f(ub[j])}"]
    return "\n".join(o + ["ENDATA", ""])
if __name__ == "__main__":
    ver, t, s0, N, th, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]; tmp = tempfile.mktemp(suffix=".mps")
    if ver == "H": import highspy
    else:
        if ver.endswith("C"): os.environ["ENOMOTO_MIP_CONGFIX"] = "0"  # その版で合同式の前処理だけを切った形
        V = "/home/user/rel040/" + ver.rstrip("C"); sys.path.insert(0, V + "/python"); from enomoto_solver import _core; assert _core.__file__.startswith(V + "/")
    with open(out + ".tmp", "w") as O:
        for sd in range(s0, s0 + N):
            s = mps(gen(t, sd)); a = time.time()
            if ver == "H":
                open(tmp, "w").write(s); h = highspy.Highs(); [h.setOptionValue(k, v) for k, v in (("output_flag", False), ("threads", 1), ("mip_rel_gap", 0.0), ("mip_abs_gap", 0.0), ("time_limit", 30.0))]; h.readModel(tmp); h.run()
                st = h.modelStatusToString(h.getModelStatus()); ok = h.getInfo().primal_solution_status == 2; v = h.getInfo().objective_function_value if ok else None; x = list(h.getSolution().col_value) if ok else None
            else: m = _core.PyModel(); m.read_mps(s); q = m.solve(None, False, 30.0, None, None, th); st, v, x = q["status"], q["objective"], q.get("x")
            O.write(json.dumps(dict(s=sd, st=st, v=v, x=None if x is None else list(x), t=round(time.time() - a, 2))) + "\n"); O.flush()
    os.replace(out + ".tmp", out); os._exit(0)

"""並べ直し (ENOMOTO_MIP_REORDER) の正しさの fuzz。札は環境変数で与え、1 プロセスに 1 つの腕。
python3 fuzz_reorder.py 問題数 開始の種 [big]
- 乱数の小さな MIP (scripts/mip_fuzz_vs_highs.py の gen と同じ形。big なら列 40〜120・行 20〜80) と、その行・列を混ぜた写しを解く。
- 確かめる: HiGHS と状態・最適値が合う / 返った x が元の並びの問題で実行可能で整数で、目的の値が返った objective と合う /
  混ぜた写しの最適値が元と合う / node_limit=1・2 で止めた暫定解 (途中の解) も元の並びで実行可能。
- 標準エラーの "MIP: REORDER" の行から、門が開いた (並べ直した) 数を数える。"""
import os, random, sys, tempfile, time, highspy
from enomoto_solver import Model
inf = float('inf'); BIG = len(sys.argv) > 3 and sys.argv[3] == 'big'
def gen(seed):
    g = random.Random(seed)
    n = g.randint(40, 120) if BIG else g.randint(3, 25); m = g.randint(20, 80) if BIG else g.randint(2, 15)
    lo = []; up = []; c = []; it = []
    for j in range(n):
        t = g.randrange(5)
        if t == 0: l, u = 0.0, inf
        elif t == 1: l = -float(g.randrange(5)); u = l + 1 + g.randrange(10)
        elif t in (2, 3): l, u = 0.0, 1.0
        else: l, u = -5.0, inf
        lo.append(l); up.append(u); c.append(round((g.random() - 0.5) * 20, 2)); it.append(g.random() < 0.7)
    x0 = []
    for j in range(n):
        v = (lo[j] + (up[j] - lo[j]) * g.random()) if up[j] < inf else lo[j] + 3 * g.random()
        if it[j]: v = round(v); v = min(max(v, lo[j]), up[j])
        x0.append(v)
    rows = []; rlo = []; rup = []
    for i in range(m):
        r = {}
        for _ in range(2 + g.randrange(min(n, 6))):
            j = g.randrange(n); v = float(round((g.random() - 0.5) * 20))
            if v != 0: r[j] = v
        r = list(r.items())
        if not r: continue
        act = sum(v * x0[j] for j, v in r); t = g.randrange(4)
        if t == 0: rlo.append(-inf); rup.append(act + g.random() * 3)
        elif t == 1: rlo.append(act - g.random() * 3); rup.append(inf)
        elif t == 2: rlo.append(act - g.random() * 2); rup.append(act + g.random() * 2)
        else: rlo.append(act); rup.append(act)
        rows.append(r)
    rows.append([(j, 1.0) for j in range(n)]); rlo.append(-inf); rup.append(sum(abs(v) for v in x0) + 20)
    rows.append([(j, 1.0) for j in range(n)]); rlo.append(-sum(abs(v) for v in x0) - 20); rup.append(inf)
    return lo, up, c, it, rows, rlo, rup
def shuffled(lp, seed):
    lo, up, c, it, rows, rlo, rup = lp; g = random.Random(f"shuf:{seed}"); n = len(lo)
    cp = list(range(n)); g.shuffle(cp); inv = [0] * n
    for q, j in enumerate(cp): inv[j] = q
    rp = list(range(len(rows))); g.shuffle(rp)
    rows2 = [[(inv[j], v) for j, v in sorted(rows[i], key=lambda e: g.random())] for i in rp]
    return [lo[j] for j in cp], [up[j] for j in cp], [c[j] for j in cp], [it[j] for j in cp], rows2, [rlo[i] for i in rp], [rup[i] for i in rp]
def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9); K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(h.modelStatusToString(h.getModelStatus()), '?'), h.getInfo().objective_function_value
ERR = tempfile.TemporaryFile(mode='w+b')
def ours(lp, **kw):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    sys.stderr.flush(); ERR.seek(0); ERR.truncate(); save = os.dup(2); os.dup2(ERR.fileno(), 2)
    try: s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), log=False, **kw)
    finally: os.dup2(save, 2); os.close(save)
    ERR.seek(0); err = ERR.read().decode(errors='replace')
    x = [M._solution_x[j] for j in range(len(xs))] if M._solution_x is not None else None
    return s.status, s.objective, x, err
def check_x(lp, x, obj):
    lo, up, c, it, rows, rlo, rup = lp; tol = 1e-6
    for j, v in enumerate(x):
        if v < lo[j] - tol or v > up[j] + tol: return f"col {j} bound {v} not in [{lo[j]}, {up[j]}]"
        if it[j] and abs(v - round(v)) > 1e-6: return f"col {j} not integral {v}"
    for i, (r, l, u) in enumerate(zip(rows, rlo, rup)):
        a = sum(v * x[j] for j, v in r); s = tol * (1 + sum(abs(v * x[j]) for j, v in r))
        if a < l - s or a > u + s: return f"row {i} activity {a} not in [{l}, {u}]"
    z = sum(cc * v for cc, v in zip(c, x))
    if obj is not None and abs(z - obj) > 1e-6 * (1 + abs(z)): return f"objective {obj} but c x = {z}"
    return None
N = int(sys.argv[1]); start = int(sys.argv[2]); bad = 0; opened = 0; solves = 0; t0 = time.time()
def fail(*a):
    global bad
    bad += 1
    if bad <= 20: print("BAD", *a, flush=True)
for seed in range(start, start + N):
    lp = gen(seed); hs, ho = highs(lp); ref = None
    for tag, q in (("orig", lp), ("shuf", shuffled(lp, seed))):
        st, ob, x, err = ours(q); solves += 1; opened += "use reordered" in err
        if "panicked" in err: fail(seed, tag, "panic")
        if st != hs or (st == 'optimal' and abs(ob - ho) > 1e-6 * (1 + abs(ho))): fail(seed, tag, "status/objective", st, ob, "highs", hs, ho)
        if x is not None:
            e = check_x(q, x, ob)
            if e: fail(seed, tag, "x", e)
        for nl in (1, 2):
            st2, ob2, x2, err2 = ours(q, node_limit=nl); solves += 1
            if "panicked" in err2: fail(seed, tag, "panic node_limit", nl)
            if x2 is not None:
                e = check_x(q, x2, ob2)
                if e: fail(seed, tag, f"x node_limit={nl}", e)
            if hs == 'optimal' and ob2 is not None and ob2 < ho - 1e-6 * (1 + abs(ho)): fail(seed, tag, "incumbent better than optimum", nl, ob2, ho)
print("bad", bad, "of", N, "reordered", opened, "of", solves // 3, "solves", solves, "time %.1f" % (time.time() - t0), flush=True)

"""クリークの延長が上限に着く形の fuzz ("ENOMOTO_MIP_CLQEXT_ORDER" の l・r のやり直しを通す)。確かめる物は analysis/reorder_20261227/fuzz_reorder.py と同じ。
python3 fuzz_clqcap.py 問題数 開始の種。問題: 重いナップサックで密な衝突を作り、2 文字の集合詰め込みの行を延ばさせる (一部は否定の文字)
- 元の並びと、その行・列を混ぜた写しを解く。redo は長い順のやり直しが起きた数 (元の並び・写し)。
- 確かめる: HiGHS と状態・最適値が合う / 返った x が元の並びの問題で実行可能で整数で、目的の値が返った objective と合う /
  混ぜた写しの最適値が元と合う / node_limit=1・2 で止めた暫定解 (途中の解) も元の並びで実行可能。
- 標準エラーの "MIP: REORDER" の行から、門が開いた (並べ直した) 数を数える。"""
import os, random, sys, tempfile, time, highspy
from enomoto_solver import Model
inf = float('inf'); BIG = len(sys.argv) > 3 and sys.argv[3] == 'big'
def gen(seed):
    g = random.Random(seed); nb = g.randint(20, 45); nc = g.randint(0, 3); n = nb + nc
    neg = {j for j in range(nb) if g.random() < 0.15}  # この列は 1 - x を文字に使う
    lo = [0.0] * n; up = [1.0] * nb + [float(g.randint(2, 9)) for _ in range(nc)]; it = [True] * nb + [g.random() < 0.5 for _ in range(nc)]
    c = [round((g.random() * 10 + 1) * (1 if j in neg else -1), 2) for j in range(n)]
    lit = lambda j: -1.0 if j in neg else 1.0
    rows, rlo, rup = [], [], []
    def pack(S): rows.append([(j, lit(j)) for j in S]); rlo.append(-inf); rup.append(1.0 - sum(j in neg for j in S))
    for _ in range(g.randint(4, 8)):  # 重みが容量の半分前後のナップサック: 少ない非零で多くの衝突を作る。負の係数の列は 1 - x
        S = g.sample(range(nb), g.randint(nb // 2, 3 * nb // 4)); w = {j: float(g.randint(35, 80)) for j in S}
        rows.append([(j, w[j] * lit(j)) for j in S]); rlo.append(-inf); rup.append(100.0 - sum(w[j] for j in S if j in neg))
    for _ in range(g.randint(nb // 2, 2 * nb)): pack(g.sample(range(nb), 2))
    for _ in range(g.randint(0, 4)): pack(g.sample(range(nb), g.randint(3, 6)))
    for _ in range(g.randint(1, 3)):  # ナップサック (連続・一般整数も)。全部の文字が 0 の点は満たす
        a = [(j, float(g.randint(1, 9))) for j in g.sample(range(n), g.randint(3, 8))]
        rows.append(a); rlo.append(-inf); rup.append(float(sum(v for j, v in a if j in neg) + g.randint(1, 15)))
    if g.random() < 0.3:  # 被覆 (どれか 1 つは選ぶ)
        S = g.sample(range(nb), g.randint(2, 6)); rows.append([(j, lit(j)) for j in S]); rlo.append(1.0 - sum(j in neg for j in S)); rup.append(inf)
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
N = int(sys.argv[1]); start = int(sys.argv[2]); bad = 0; opened = 0; redo = [0, 0]; solves = 0; t0 = time.time()
def fail(*a):
    global bad
    bad += 1
    if bad <= 20: print("BAD", *a, flush=True)
for seed in range(start, start + N):
    lp = gen(seed); hs, ho = highs(lp); ref = None
    for tag, q in (("orig", lp), ("shuf", shuffled(lp, seed))):
        st, ob, x, err = ours(q); solves += 1; opened += "use reordered" in err; redo[tag == "shuf"] += "starting over from the longest rows" in err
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
print("bad", bad, "of", N, "redo orig/shuf", redo, "reordered", opened, "of", solves // 3, "solves", solves, "time %.1f" % (time.time() - t0), flush=True)

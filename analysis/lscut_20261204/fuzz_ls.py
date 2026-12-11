"""ロットサイズ型の乱数の問題で、ENOMOTO_MIP_LSCUT=1 の当方と HiGHS の最適値を突き合わせる: ENOMOTO_MIP_LSCUT=1 python fuzz_ls.py 件数 [開始シード]
品目ごとに T 期の在庫の流れ  Σ_m a_m x_{m,t} + s_{t-1} − s_t = d_t  (行全体に正負の倍率をかけて符号・尺度を乱す)、
段取り x_{m,t} ≤ U y_{m,t}、倉庫の容量 Σ_i s_{i,t} ≤ W_t (一部)、期ごとの共有の容量 (一部)、初期在庫の列 (一部)、輪 (最後の期の在庫が最初の期の在庫、一部)、負の需要 (返品、一部)、終わりの在庫の列の有無。"""
import os, random, sys, time
import highspy
from enomoto_solver import Model
inf = float("inf")

def gen(seed):
    g = random.Random(seed)
    items, T = g.randint(2, 5), g.randint(8, 20)
    nm = g.randint(1, 2)  # 1 期あたりの生産の列 (機械) の数
    lo, up, c, it = [], [], [], []
    def var(l, u, cost, isint):
        lo.append(l); up.append(u); c.append(cost); it.append(isint); return len(lo) - 1
    rows, rlo, rup = [], [], []
    cap_terms = [[] for _ in range(T)]
    stor_terms = [[] for _ in range(T)]
    for i in range(items):
        d = [float(g.randint(0, 9)) if g.random() > 0.03 else -float(g.randint(1, 2)) for _ in range(T)]
        cyc = g.random() < 0.3  # 輪 (最後の期の在庫が最初の期に戻る)
        s_prev = var(0.0, float(g.randint(0, 6)) if not cyc else float(g.randint(15, 60)), 0.0 if not cyc else 1.0, False) if (cyc or g.random() < 0.3) else None
        s_first = s_prev
        for t in range(T):
            terms = []
            for m in range(nm):
                a = g.choice([1.0, 1.0, 2.0, 0.5])
                U = float(g.randint(10, 40))
                x = var(0.0, U, float(g.randint(0, 3)), g.random() < 0.2)
                y = var(0.0, 1.0, float(g.randint(1, 25)), True)
                rows.append([(x, 1.0), (y, -U)]); rlo.append(-inf); rup.append(0.0)
                terms.append((x, a)); cap_terms[t].append((x, float(g.randint(1, 3))))
            last = t == T - 1
            s_next = s_first if (last and cyc) else None if (last and g.random() < 0.5) else var(0.0, float(g.randint(15, 60)), float(g.randint(1, 3)), False)
            r = list(terms)
            if s_prev is not None: r.append((s_prev, 1.0))
            if s_next is not None: r.append((s_next, -1.0))
            k = g.choice([1.0, -1.0, 3.0, -0.5])
            rows.append([(j, k * v) for j, v in r]); rlo.append(k * d[t]); rup.append(k * d[t])
            if s_next is not None and not (last and cyc): stor_terms[t].append((s_next, 1.0))
            s_prev = s_next
    if g.random() < 0.5:
        for t in range(T):
            rows.append(cap_terms[t]); rlo.append(-inf); rup.append(float(g.randint(30, 120)))
    for t in range(T):  # 倉庫の容量 (在庫の列を等号 2 本の外にも出す。前処理の二連の消去で在庫が消えないように)
        if stor_terms[t] and g.random() < 0.8:
            rows.append(stor_terms[t]); rlo.append(-inf); rup.append(float(g.randint(8, 40)))
    return lo, up, c, it, rows, rlo, rup

def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j], up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value

def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum((cc * x for cc, x in zip(c, xs)), 0.0 * xs[0]))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    return s.status, s.objective

N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time(); stats = {}
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo = ours(lp)
    hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(hs, hs)
    stats[hmap] = stats.get(hmap, 0) + 1
    ok = (hmap == os_) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
print("bad", bad, "of", N, stats, "time %.1f" % (time.time() - t0))

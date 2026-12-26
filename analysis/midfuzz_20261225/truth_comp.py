"""HiGHS が 60 秒で解けない問題の真の値を決める: 行でつながった列の成分に分け、成分ごとに HiGHS (1T・ギャップ 0・秒の上限) で解いて足す。
成分が 1 つなら HiGHS の長い走り。解は丸めて元の行で確かめる。全成分が最適のときだけ表に書く。

python3 truth_comp.py 表.json 秒 MPS...   (表は {名前: 値}。あれば追記、すでにある名前は飛ばす。judge.py の MF_TRUE_EXTRA に渡せる)
"""
import json, os, sys, time
import highspy
import numpy as np
from judge import check


def comps(lp):
    n = lp.num_col_; par = list(range(n))
    def f(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    A = lp.a_matrix_; st, ix = A.start_, A.index_
    first = {}
    for j in range(n):
        for k in range(st[j], st[j + 1]):
            i = ix[k]
            if i in first: par[f(j)] = f(first[i])
            else: first[i] = j
    g = {}
    for j in range(n): g.setdefault(f(j), []).append(j)
    return list(g.values())


def solve_sub(lp, cols, tl):
    cs = set(cols); cm = {j: q for q, j in enumerate(cols)}
    A = lp.a_matrix_; st, ix, vl = A.start_, A.index_, A.value_
    rows = sorted({ix[k] for j in cols for k in range(st[j], st[j + 1])}); rm = {i: q for q, i in enumerate(rows)}
    s = highspy.HighsLp(); s.num_col_, s.num_row_ = len(cols), len(rows)
    s.col_cost_ = [lp.col_cost_[j] for j in cols]; s.col_lower_ = [lp.col_lower_[j] for j in cols]; s.col_upper_ = [lp.col_upper_[j] for j in cols]
    s.row_lower_ = [lp.row_lower_[i] for i in rows]; s.row_upper_ = [lp.row_upper_[i] for i in rows]
    S, I, V = [0], [], []
    for j in cols:
        for k in range(st[j], st[j + 1]): I.append(rm[ix[k]]); V.append(vl[k])
        S.append(len(I))
    s.a_matrix_.format_ = highspy.MatrixFormat.kColwise; s.a_matrix_.start_, s.a_matrix_.index_, s.a_matrix_.value_ = S, I, V
    s.a_matrix_.num_col_, s.a_matrix_.num_row_ = len(cols), len(rows)
    s.integrality_ = [lp.integrality_[j] for j in cols]
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('time_limit', tl)
    h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('mip_abs_gap', 0.0); h.passModel(s); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return None, h.modelStatusToString(h.getModelStatus())
    return np.array(h.getSolution().col_value), 'Optimal'


if __name__ == '__main__':
    out, tl = sys.argv[1], float(sys.argv[2]); D = json.load(open(out)) if os.path.exists(out) else {}
    for f in sys.argv[3:]:
        n = os.path.basename(f).rsplit('.mps', 1)[0]
        if n in D: continue
        rd = highspy.Highs(); rd.setOptionValue('output_flag', False); rd.readModel(f); lp = rd.getLp()
        t = time.perf_counter(); x = np.zeros(lp.num_col_); ok = True; C = comps(lp)
        for cols in C:
            y, st = solve_sub(lp, cols, tl)
            if y is None: ok = False; print(n, 'component', len(cols), 'cols', st, flush=True); break
            x[cols] = y
        if not ok: continue
        it = [j for j, q in enumerate(lp.integrality_) if int(q) == 1]; x[it] = np.round(x[it]); v, o = check(lp, x)
        print(n, len(C), 'components', f'{time.perf_counter() - t:.1f}s', o, 'viol', v, flush=True)
        if v < 1e-6: D[n] = o; json.dump(D, open(out, 'w'), indent=0)

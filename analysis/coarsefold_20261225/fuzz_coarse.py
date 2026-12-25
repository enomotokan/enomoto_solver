"""粗い畳みの正しさの乱数の確かめ: 畳んだ MIP の最適値 ≤ 元の MIP の最適値 (最小化の形) を HiGHS で比べる。

python fuzz_coarse.py 問題の数 種
  ほぼ同じ列の組 (係数に小さな揺れ) を持つ小さな MIP を作る。向き (最大化)・負の下限・下限 −∞ の列・自由な列・幅のある行も混ぜる。
  粗さは 0・0.01・0.1・0.5・2 の 5 つ。畳んだ側が実行不能なら元も実行不能でなければならない。
"""
import os, sys, tempfile
import numpy as np
import highspy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coarse as C

INF = highspy.kHighsInf


def solve(h):
    h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('time_limit', 30.0)
    h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('mip_abs_gap', 0.0); h.run()
    st = h.modelStatusToString(h.getModelStatus())
    return st, (h.getInfo().objective_function_value if st == 'Optimal' else None)


def gen(rng):
    nb = rng.integers(1, 5); bs = rng.integers(1, 5, nb); n = int(bs.sum())
    m = int(rng.integers(2, 8)); noise = rng.choice([0.0, 0.01, 0.1, 0.4])
    base = rng.integers(-4, 6, (m, nb)).astype(float) * (rng.random((m, nb)) < 0.7)
    A = np.repeat(base, bs, axis=1) * (1 + noise * rng.standard_normal((m, n)))
    A = np.round(A, 3)
    cb = rng.integers(-5, 6, nb).astype(float); c = np.round(np.repeat(cb, bs) * (1 + noise * rng.standard_normal(n)), 3)
    isint = np.repeat(rng.random(nb) < 0.7, bs)
    lo = np.zeros(n); up = np.full(n, float(rng.integers(1, 6)))
    for j in range(n):
        u = rng.random()
        if u < 0.1: lo[j] = -float(rng.integers(1, 4))
        elif u < 0.15: lo[j] = -INF
        elif u < 0.18: lo[j], up[j] = -INF, INF
    x0 = np.where(isint, np.round(np.clip(rng.uniform(np.maximum(lo, -3), np.minimum(up, 5)), -3, 5)), rng.uniform(np.maximum(lo, -3), np.minimum(up, 5)))
    ax = A @ x0
    rlo = np.full(m, -INF); rup = np.full(m, INF)
    for i in range(m):
        u = rng.random(); s = rng.uniform(0, 3)
        if u < 0.35: rlo[i] = np.floor(ax[i] - s)
        elif u < 0.7: rup[i] = np.ceil(ax[i] + s)
        elif u < 0.85: rlo[i] = rup[i] = round(ax[i], 6) if noise == 0 else np.floor(ax[i])
        else: rlo[i], rup[i] = np.floor(ax[i] - s), np.ceil(ax[i] + s)
    # 下限 −∞ の列の目的は向きによっては無限になるので、上限・下限の片方を必ず残す行で抑える
    rlo = np.append(rlo, -50.0); rup = np.append(rup, 50.0); A = np.vstack([A, np.ones(n)])
    lp = highspy.HighsLp(); lp.num_col_ = n; lp.num_row_ = m + 1
    lp.col_cost_ = c; lp.col_lower_ = lo; lp.col_upper_ = up; lp.row_lower_ = rlo; lp.row_upper_ = rup
    if rng.random() < 0.3: lp.sense_ = highspy.ObjSense.kMaximize
    lp.offset_ = float(rng.integers(-3, 4))
    cols = [np.nonzero(A[:, j])[0] for j in range(n)]
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = np.concatenate([[0], np.cumsum([len(t) for t in cols])]).astype(np.int32)
    lp.a_matrix_.index_ = np.concatenate(cols).astype(np.int32); lp.a_matrix_.value_ = np.concatenate([A[t, j] for j, t in enumerate(cols)])
    lp.a_matrix_.num_col_ = n; lp.a_matrix_.num_row_ = m + 1
    lp.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in isint]
    return lp


if __name__ == '__main__':
    N, seed = int(sys.argv[1]), int(sys.argv[2]); rng = np.random.default_rng(seed)
    d = tempfile.mkdtemp(); bad = 0; cnt = {}; shrunk = 0
    for k in range(N):
        lp = gen(rng); h = highspy.Highs(); h.setOptionValue('output_flag', False); h.passModel(lp); f = f'{d}/r{k}.mps'; h.writeModel(f)
        P = C.load(f)
        h0 = highspy.Highs(); h0.readModel(f); st0, v0 = solve(h0)
        if st0 == 'Optimal': v0 = P['sign'] * v0  # 最小化の形
        for e in (0.0, 0.01, 0.1, 0.5, 2.0):
            Cc = C.coarse(P, e); hc = C.build(Cc, True); st, v = solve(hc)
            if Cc['Q'] < P['n']: shrunk += 1
            key = (st0, st); cnt[key] = cnt.get(key, 0) + 1
            wrong = (st0 == 'Optimal' and st == 'Optimal' and v > v0 + 1e-6 * (1 + abs(v0))) or (st == 'Infeasible' and st0 == 'Optimal')
            if wrong:
                bad += 1; print('BAD', k, e, st0, v0, st, v, f, flush=True)
    print('runs', N * 5, 'shrunk', shrunk, 'bad', bad, cnt)

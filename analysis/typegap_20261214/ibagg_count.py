"""試作 IBAGG (src/mip/ibagg.rs) の型に当たる行と分けた組の数を、元の MPS で数える (前処理の前なので目安)。GtBL 2026-12-14。
使い方: python3 ibagg_count.py 問題 ...  → 1 問 1 行の JSON。
型: 0-1 列がちょうど 1 本 (y)、一般整数なし、残りは連続列で、向きをそろえた Σ a_i x_i + c y ≤ r で a_i > 0・c < 0・連続列の下限が有限。
組 (y, k): b_k = (r − Σ_{i≠k} a_i lo_i)/a_k、u_k = min(y = 1 の値, 列の上限, ほかの行から出る上限)。u_k > b_k のものを数える。"""
import json, sys
import highspy
import numpy as np

for name in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f".miplib_cache/{name}.mps")
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    st = np.array(lp.a_matrix_.start_); ix = np.array(lp.a_matrix_.index_); va = np.array(lp.a_matrix_.value_)
    it = np.array([int(t) != 0 for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    isb = it & (lo >= 0) & (up <= 1) & (lo < up)
    rows = [[] for _ in range(m)]; cols = [[] for _ in range(n)]
    for j in range(n):
        for k in range(st[j], st[j + 1]):
            rows[ix[k]].append((j, va[k])); cols[j].append((ix[k], va[k]))
    mn = np.zeros(m); mni = np.zeros(m, int); mx = np.zeros(m); mxi = np.zeros(m, int)
    for i, r in enumerate(rows):
        for j, a in r:
            a_lo, a_up = (a * lo[j], a * up[j]) if a > 0 else (a * up[j], a * lo[j])
            if np.isfinite(a_lo): mn[i] += a_lo
            else: mni[i] += 1
            if np.isfinite(a_up): mx[i] += a_up
            else: mxi[i] += 1
    cache = {}
    def colub(k):
        if k in cache: return cache[k]
        u = up[k]
        for i, a in cols[k]:
            if a > 0 and np.isfinite(ru[i]):
                own = a * lo[k]; oi = not np.isfinite(own)
                if mni[i] - oi == 0: u = min(u, (ru[i] - (mn[i] if oi else mn[i] - own)) / a)
            elif a < 0 and np.isfinite(rl[i]):
                own = a * lo[k]; oi = not np.isfinite(own)
                if mxi[i] - oi == 0: u = min(u, ((mx[i] if oi else mx[i] - own) - rl[i]) / (-a))
        cache[k] = u; return u
    nrows = 0; nlinks = 0
    for i, r in enumerate(rows):
        if len(r) < 2: continue
        ys = [(j, a) for j, a in r if isb[j]]
        if len(ys) != 1 or any(it[j] and not isb[j] for j, _ in r): continue
        y, cy = ys[0]; hit = False
        for s, rr in ((1.0, ru[i]), (-1.0, -rl[i])):
            if not np.isfinite(rr) or s * cy >= 0: continue
            cs = [(j, s * a) for j, a in r if j != y]
            if any(a <= 0 or not np.isfinite(lo[j]) or it[j] for j, a in cs): continue
            ls = sum(a * lo[j] for j, a in cs)
            for k, a in cs:
                if lo[k] == up[k]: continue
                rest = ls - a * lo[k]; b = (rr - rest) / a; u = min((rr - s * cy - rest) / a, colub(k))
                if np.isfinite(u) and u > b + 1e-9 * (1 + abs(b)): nlinks += 1; hit = True
        nrows += hit
    print(json.dumps({"problem": name, "rows": nrows, "links": nlinks}), flush=True)

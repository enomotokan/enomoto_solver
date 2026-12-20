# DP でだけ出る固定 (列, 禁じられる値) を、今の先端の前処理後の列の境界と比べる
import sys, json, importlib.util, numpy as np, highspy, os
spec = importlib.util.spec_from_file_location('d', 'dpscan.py'); d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
def fixes(path):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(path); lp = h.getLp()
    n = lp.num_col_; integ = np.array([int(x) for x in lp.integrality_]); lb = np.array(lp.col_lower_); ub = np.array(lp.col_upper_)
    rl = np.array(lp.row_lower_); ru = np.array(lp.row_upper_); A = lp.a_matrix_; st = np.array(A.start_); ix = np.array(A.index_); vv = np.array(A.value_)
    small = (integ > 0) & np.isfinite(lb) & np.isfinite(ub) & (ub - lb <= d.KMAX); two = np.isfinite(rl) & np.isfinite(ru)
    rows = {}
    for j in range(n):
        for k in range(st[j], st[j+1]):
            if two[ix[k]]: rows.setdefault(ix[k], []).append((j, vv[k]))
    out = set()
    for i, terms in rows.items():
        if not all(small[j] for j, _ in terms): continue
        res = d.intify([a for _, a in terms], rl[i], ru[i])
        if res is None: continue
        ia, L, U = res; items = []; meta = []
        for (j, _), a in zip(terms, ia):
            u = int(round(ub[j]-lb[j])); l0 = int(round(lb[j])); L -= a*l0; U -= a*l0; flip = a < 0
            if flip: L -= a*u; U -= a*u; a = -a
            if a != 0 and u > 0: items.append((a, u)); meta.append((j, l0, u, flip))
        if not items: continue
        S = sum(a*u for a, u in items); L2 = max(L, 0); U2 = min(U, S)
        if L2 == 0 and U2 == S or U < 0 or L > S or len(items)*(U2+1) > d.FIX_MAX: continue
        mask = (1 << (U2+1)) - 1; fw = [1]; cur = 1
        for a, u in items:
            nx = cur
            for v in range(1, u+1): nx |= cur << (v*a)
            cur = nx & mask; fw.append(cur)
        W = U2-L2; rb = 1 << U2; rbs = [None]*(len(items)+1); rbs[-1] = rb
        for k in range(len(items)-1, -1, -1):
            a, u = items[k]; nx = rb
            for v in range(1, u+1): nx |= rb >> (v*a)
            rb = nx; rbs[k] = rb
        for k, (a, u) in enumerate(items):
            rd = rbs[k+1]; sp = 1
            while sp*2 <= W+1: rd |= rd >> sp; sp *= 2
            if sp < W+1: rd |= rd >> (W+1-sp)
            for v in range(u+1):
                if (fw[k] & (rd >> (v*a))) == 0 and not (v*a > U2 or v*a + S - a*u < L2):
                    j, l0, uu, flip = meta[k]; x = l0 + (uu - v if flip else v); out.add((j, x))
    return out, n
name, orig, pre = sys.argv[1:4]
fx, n = fixes(orig)
h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(pre); lp = h.getLp()
plb = np.array(lp.col_lower_); pub = np.array(lp.col_upper_)
assert lp.num_col_ == n, (lp.num_col_, n)
already = sum(1 for j, x in fx if x < plb[j] - 1e-9 or x > pub[j] + 1e-9)
# 列ごとに、前処理後の境界の内側で DP が許す値の最小・最大を求め、境界が締まる列を数える
h0 = highspy.Highs(); h0.setOptionValue('output_flag', False); h0.readModel(orig); l0 = h0.getLp()
olb = np.array(l0.col_lower_); oub = np.array(l0.col_upper_); integ = np.array([int(x) for x in l0.integrality_])
bad = {}
for j, x in fx: bad.setdefault(j, set()).add(x)
tight = 0; fixed = 0; binfix = 0
for j, xs in bad.items():
    lo = int(round(max(olb[j], plb[j]))); up = int(round(min(oub[j], pub[j])))
    ok = [x for x in range(lo, up + 1) if x not in xs]
    if not ok: continue
    if min(ok) > lo or max(ok) < up:
        tight += 1
        if min(ok) == max(ok): fixed += 1
        if oub[j] - olb[j] == 1: binfix += 1
print(json.dumps({"problem": name, "dp_only": len(fx), "already_excluded_by_presolve": already, "cols_with_dp_values": len(bad), "cols_bound_tightened_beyond_presolve": tight, "cols_fixed": fixed, "binary_fixed": binfix}))

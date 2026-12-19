"""単体表の行から GMI カットを作り、全部足して LP を解き直す (HiGHS の LP、1 ラウンドごと)。
python gmi.py <mps> [ラウンド数] [選び: all|top<k>]"""
import highspy, numpy as np, math, sys
mps = sys.argv[1]; R = int(sys.argv[2]) if len(sys.argv) > 2 else 5; SEL = sys.argv[3] if len(sys.argv) > 3 else "all"
src = highspy.Highs(); src.setOptionValue("output_flag", False); src.readModel(mps); lp = src.getLp()
n0, m = lp.num_col_, lp.num_row_
isint0 = [lp.integrality_[j] != highspy.HighsVarType.kContinuous for j in range(n0)] if len(lp.integrality_) else [False]*n0
A = lp.a_matrix_; rows = [[] for _ in range(m)]
for j in range(n0):
    for k in range(A.start_[j], A.start_[j+1]): rows[A.index_[k]].append((j, A.value_[k]))
# 等式の形: 行 i に s_i (行の値) を足し a_i x - s_i = 0、s_i は [lo_i, up_i]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("presolve", "off")
inf = highspy.kHighsInf
cost = list(lp.col_cost_) + [0.0]*m
lo = list(lp.col_lower_) + list(lp.row_lower_); up = list(lp.col_upper_) + list(lp.row_upper_)
h.addVars(n0 + m, np.array(lo), np.array(up)); h.changeColsCost(n0+m, np.arange(n0+m, dtype=np.int32), np.array(cost))
for i in range(m):
    idx = [j for j, _ in rows[i]] + [n0 + i]; val = [v for _, v in rows[i]] + [-1.0]
    h.addRow(0.0, 0.0, len(idx), np.array(idx, dtype=np.int32), np.array(val))
# 行が整数でできていれば s_i も整数 (係数がすべて整数で列がすべて整数)
isint = isint0 + [all(isint0[j] and abs(v - round(v)) < 1e-12 for j, v in rows[i]) for i in range(m)]
N = n0 + m
def solve():
    h.run(); return h.getInfo().objective_function_value
print("LP", solve())
cuts = []
for rnd in range(R):
    x = np.array(h.getSolution().col_value); bv = h.getBasicVariables()[1]
    L = np.array(h.getLp().col_lower_); U = np.array(h.getLp().col_upper_); nc = h.getNumCol()
    newc = []
    for r, b in enumerate(bv):
        if b < 0 or b >= N or not isint[b]: continue
        f0 = x[b] - math.floor(x[b])
        if f0 < 1e-3 or f0 > 1 - 1e-3: continue
        st, row = h.getReducedRow(r)
        # x_b + sum_{j != b} row_j x_j = rhs (row は B^-1 A、基底の列は単位)
        coef = {}; rhs = x[b]
        ok = True
        for j in range(nc):
            a = row[j]
            if j == b or abs(a) < 1e-11: continue
            # 非基底を境界からの距離 y に: x_j = L_j + y (下限) か U_j - y (上限)
            if abs(x[j] - L[j]) <= abs(U[j] - x[j]): at, sgn = L[j], 1.0
            else: at, sgn = U[j], -1.0
            if not math.isfinite(at): ok = False; break
            coef[j] = (a * sgn, at, sgn)
        if not ok: continue
        # x_b + sum a' y = rhs - sum a at  ... 距離の形で b0 = x_b の値 (非基底は境界上)
        b0 = x[b]; f0 = b0 - math.floor(b0)
        # GMI: sum g_j y_j >= 1
        g = {}
        for j, (a, at, sgn) in coef.items():
            intj = j < N and isint[j] and abs(at - round(at)) < 1e-9
            if intj:
                fj = a - math.floor(a); gj = min(fj / f0, (1 - fj) / (1 - f0))
            else:
                gj = a / f0 if a >= 0 else -a / (1 - f0)
            if gj > 1e-12: g[j] = (gj, at, sgn)
        # y を x に戻す: y = sgn (x - at)  →  sum g sgn x >= 1 + sum g sgn at
        cx = {}; c0 = 1.0
        for j, (gj, at, sgn) in g.items():
            cx[j] = cx.get(j, 0.0) + gj * sgn; c0 += gj * sgn * at
        act = sum(v * x[j] for j, v in cx.items()); nrm = math.sqrt(sum(v*v for v in cx.values()))
        eff = (c0 - act) / nrm if nrm > 0 else 0
        if eff > 1e-6: newc.append((eff, cx, c0))
    newc.sort(key=lambda t: -t[0])
    if SEL.startswith("top"): newc = newc[:int(SEL[3:])]
    for eff, cx, c0 in newc:
        idx = np.array(list(cx.keys()), dtype=np.int32); val = np.array(list(cx.values()))
        h.addRow(c0, inf, len(idx), idx, val)
    N = h.getNumCol()
    isint += [False] * 0
    z = solve()
    print(f"round {rnd}: {len(newc)} GMI cuts (max eff {newc[0][0] if newc else 0:.4f}), LP {z:.4f}")

"""単体表の行を元の列の行に戻し (スラックを a_i x で置き換え)、δ を探す c-MIR を作って 1 ラウンドずつ足す (HiGHS の LP)。
python cmir.py <mps> [ラウンド数] [gmi も比べるか 0/1]"""
import highspy, numpy as np, math, sys
mps = sys.argv[1]; R = int(sys.argv[2]) if len(sys.argv) > 2 else 5; TOP = int(sys.argv[3]) if len(sys.argv) > 3 else 0; COVER = len(sys.argv) > 4 and sys.argv[4] in ("1", "2"); LIFT = len(sys.argv) > 4 and sys.argv[4] == "2"
src = highspy.Highs(); src.setOptionValue("output_flag", False); src.readModel(mps); lp = src.getLp()
n0, m = lp.num_col_, lp.num_row_
isint = [lp.integrality_[j] != highspy.HighsVarType.kContinuous for j in range(n0)] if len(lp.integrality_) else [False]*n0
CL = np.array(lp.col_lower_); CU = np.array(lp.col_upper_)
import os
if os.environ.get("IMPLINT"):  # 診断: 連続列を整数として扱う (HiGHS の implied integer と同じ見なし)
    isint = [True] * n0
A = lp.a_matrix_; rows = [[] for _ in range(m)]
for j in range(n0):
    for k in range(A.start_[j], A.start_[j+1]): rows[A.index_[k]].append((j, A.value_[k]))
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("presolve", "off")
inf = highspy.kHighsInf
CL = np.concatenate([CL, np.array(lp.row_lower_)]); CU = np.concatenate([CU, np.array(lp.row_upper_)])
isint = isint + [all(isint[j] and abs(v - round(v)) < 1e-12 for j, v in rows[i]) for i in range(m)]
h.addVars(n0 + m, CL, CU); h.changeColsCost(n0 + m, np.arange(n0 + m, dtype=np.int32), np.array(list(lp.col_cost_) + [0.0]*m))
for i in range(m):
    idx = [j for j, _ in rows[i]] + [n0 + i]; val = [v for _, v in rows[i]] + [-1.0]
    h.addRow(0.0, 0.0, len(idx), np.array(idx, dtype=np.int32), np.array(val))
CLl = list(CL); CUl = list(CU)
def solve():
    h.run(); return h.getInfo().objective_function_value
print("LP", solve())

def mir_best(base, beta, x):
    CL = np.array(CLl); CU = np.array(CUl)
    """base: {列: 係数} で base·x <= beta。整数列は 0-1/一般整数、連続列は境界で置き換える。最良の (効き, 係数, 右辺) を返す"""
    # 連続列: 係数 > 0 なら下限で落とす (弱める)、係数 < 0 なら下限で s に (s >= 0)。上限が近ければ上限で
    ints = {}; b = beta; s_terms = {}  # s = sum s_terms * (x - bound) >= 0 の形で lhs から引く量
    for j, a in base.items():
        if abs(a) < 1e-12: continue
        if CL[j] == CU[j]:
            b -= a * CL[j]; continue   # 固定された列は定数
        if isint[j]:
            ints[j] = a; continue
        l, u = CL[j], CU[j]
        use_u = math.isfinite(u) and (not math.isfinite(l) or (u - x[j]) < (x[j] - l))
        if not use_u:
            if not math.isfinite(l): return None
            b -= a * l  # a(x-l) を残す
            if a < 0: s_terms[j] = (-a, l, 1.0)   # -|a|(x-l): s = |a|(x-l)
            # a > 0: a(x-l) >= 0 を落とす (弱める)
        else:
            b -= a * u  # a(x-u) = -a(u-x)
            if a > 0: s_terms[j] = (a, u, -1.0)    # -a(u-x): s = a(u-x)
    best = None
    deltas = sorted({abs(a) for j, a in ints.items() if 1e-6 < x[j] - CL[j] and CU[j] - x[j] > 1e-6})
    cand_d = set()
    for d in deltas:
        for k in (1, 2, 4, 8): cand_d.add(d / k)
    if not cand_d: cand_d = {1.0}
    # 混合 0-1 被覆 (Marchand・Wolsey、持ち上げなし): 0-1 列を a > 0 になるよう補い、sum a z - s <= b、被覆 C (sum_C a > b、λ = sum_C a - b) で
    # sum_C min(a, λ) z_j - s <= sum_C min(a, λ) - λ。被覆は z の大きい順 (同じなら a の大きい順) に足していく
    if COVER and all(CL[j] == 0 and CU[j] == 1 for j in ints):
        z = {}; bz = b
        for j, a in ints.items():
            if a > 0: z[j] = (a, 0.0, 1.0)            # z = x
            else: bz -= a; z[j] = (-a, 1.0, -1.0)      # a x = a - a(1-x) = a + |a| z、z = 1 - x
        zv = {j: (x[j] if sg > 0 else 1 - x[j]) for j, (a, bnd, sg) in z.items()}
        if bz > 1e-9:
            order = sorted(z, key=lambda j: (-zv[j], -z[j][0]))
            C = []; tot = 0.0
            for j in order:
                C.append(j); tot += z[j][0]
                if tot > bz + 1e-9: break
            lam = tot - bz
            if lam > 1e-6:
                # 持ち上げ (HiGHS の separateLiftedMixedBinaryCover と同じ形): 被覆を係数の大きい順に並べ、a_i > λ のものの累積和 S_i で
                # φ(a) = iλ (a <= S_i - λ)、(i+1)λ + a - S_i (a <= S_i)、... 被覆の外の 0-1 列に φ(a) を付ける
                Cs = sorted(C, key=lambda j: -z[j][0]); S = []; acc = 0.0
                for j in Cs:
                    if z[j][0] - lam <= 1e-9: break
                    acc += z[j][0]; S.append(acc)
                P = len(S)
                def phi(av):
                    for i in range(P):
                        if av <= S[i] - lam: return i * lam
                        if av <= S[i]: return (i + 1) * lam + av - S[i]
                    return P * lam + av - S[P - 1]
                inC = set(C)
                cx = {}; c0 = 0.0
                for j, (a, bnd, sg) in z.items():
                    if j in inC: w = min(a, lam); c0 += w
                    elif LIFT and P > 0: w = phi(a)
                    else: continue
                    if w <= 0: continue
                    cx[j] = cx.get(j, 0.0) + w * sg; c0 += w * sg * bnd
                c0 -= lam
                for j, (a, bnd, sg) in s_terms.items():
                    cx[j] = cx.get(j, 0.0) - a * sg; c0 -= a * sg * bnd
                act = sum(v * x[j] for j, v in cx.items()); nrm = math.sqrt(sum(v*v for v in cx.values()))
                if nrm > 0:
                    eff = (act - c0) / nrm
                    if best is None or eff > best[0]: best = (eff, cx, c0)
    for comp_rule in (0, 1):
        # 補い: 0-1 列を x > 0.5 なら u - x に (comp_rule 1)、なしは下限から
        t = {}; bb = b
        for j, a in ints.items():
            l, u = CL[j], CU[j]
            if comp_rule and math.isfinite(u) and x[j] > (l + u) / 2:
                bb -= a * u; t[j] = (-a, u, -1.0)   # a x = a u - a (u - x)
            else:
                if not math.isfinite(l): return best
                bb -= a * l; t[j] = (a, l, 1.0)
        for d in cand_d:
            bd = bb / d; f = bd - math.floor(bd)
            if f < 0.01 or f > 0.99: continue
            # MIR: sum F(a/d) z - s/(d(1-f)) <= floor(bd)、F(q) = floor(q) + max(0, frac(q) - f)/(1-f)
            cx = {}; c0 = math.floor(bd)
            for j, (a, bnd, sg) in t.items():
                q = a / d; F = math.floor(q) + max(0.0, (q - math.floor(q)) - f) / (1 - f)
                # z = sg (x - bnd)
                cx[j] = cx.get(j, 0.0) + F * sg; c0 += F * sg * bnd
            for j, (a, bnd, sg) in s_terms.items():
                w = a / (d * (1 - f))  # - w * sg (x - bnd)
                cx[j] = cx.get(j, 0.0) - w * sg; c0 -= w * sg * bnd
            act = sum(v * x[j] for j, v in cx.items()); nrm = math.sqrt(sum(v*v for v in cx.values()))
            if nrm <= 0: continue
            eff = (act - c0) / nrm
            if best is None or eff > best[0]: best = (eff, cx, c0)
    return best

for rnd in range(R):
    x = np.array(h.getSolution().col_value); bv = h.getBasicVariables()[1]
    CL = np.array(CLl); CU = np.array(CUl)
    nr = h.getNumRow(); newc = []
    for r, b in enumerate(bv):
        if b < 0 or not isint[b]: continue
        if abs(x[b] - round(x[b])) < 1e-3: continue
        st, row = h.getReducedRow(r)
        # x_b + sum_{j != b} row_j x_j = x_b の値 + sum row_j x_j (非基底は今の値で等式)
        base = {j: row[j] for j in range(len(row)) if abs(row[j]) > 1e-11}
        beta = sum(v * x[j] for j, v in base.items())
        for sgn in (1.0, -1.0):
            res = mir_best({j: sgn * v for j, v in base.items()}, sgn * beta, x)
            if res and res[0] > 1e-6: newc.append(res)
    newc.sort(key=lambda t: -t[0])
    if TOP: newc = newc[:TOP]
    for eff, cx, c0 in newc:
        idx = np.array(list(cx.keys()), dtype=np.int32); val = np.array(list(cx.values()))
        # カットにもスラック列を付ける: cut·x - t = 0、t <= c0 (単体表の行がカットのスラックを列として含むように)
        k = h.getNumCol(); h.addVar(-inf, c0); h.changeColCost(k, 0.0)
        CLl.append(-inf); CUl.append(c0); isint.append(False)
        h.addRow(0.0, 0.0, len(idx) + 1, np.append(idx, k).astype(np.int32), np.append(val, -1.0))
    z = solve()
    print(f"round {rnd}: {len(newc)} cMIR cuts (max eff {newc[0][0] if newc else 0:.4f}), LP {z:.4f}")

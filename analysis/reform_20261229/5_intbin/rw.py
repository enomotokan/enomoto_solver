"""幅の狭い整数列を値ごとの 0-1 列に書き換えて MPS に書く (README の 0 節の腕)。python rw.py 入力.mps 出力.mps ext|sub|str [増やしてよい非零の割合、既定は 10 倍。道具のメモリの都合]"""
import os, sys, numpy as np
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D + "/../../bound18_20261229"); from mlib import arrays, load, rows_of
INF = float("inf")
def write(f, c, lb, ub, it, R, L, U, off):
    """repr で書くので係数は 1 ビットも変わらない。最小化だけ"""
    n = len(c); C = [[] for _ in range(n)]
    for i, r in enumerate(R):
        for j, v in r: C[j].append((i, v))
    o = open(f, "w"); w = o.write; w("NAME x\nROWS\n N OBJ\n"); fin = lambda x: abs(x) < 1e29
    for i in range(len(R)): w(f" {'E' if L[i] == U[i] else 'L' if fin(U[i]) else 'G'} R{i}\n")
    w("COLUMNS\n"); on = False
    for j in range(n):
        if bool(it[j]) != on: on = not on; w(f"    M{j} 'MARKER' {chr(39)}{'INTORG' if on else 'INTEND'}{chr(39)}\n")
        if c[j] or not C[j]: w(f"    C{j} OBJ {float(c[j])!r}\n")
        for i, v in C[j]: w(f"    C{j} R{i} {float(v)!r}\n")
    if on: w("    MEND 'MARKER' 'INTEND'\n")
    w("RHS\n")
    if off: w(f"    RHS OBJ {float(-off)!r}\n")
    for i in range(len(R)):
        r = U[i] if fin(U[i]) else L[i]
        if r: w(f"    RHS R{i} {float(r)!r}\n")
    w("RANGES\n")
    for i in range(len(R)):
        if L[i] != U[i] and fin(L[i]) and fin(U[i]): w(f"    RNG R{i} {float(U[i] - L[i])!r}\n")
    w("BOUNDS\n")
    for j in range(n):
        l, u = lb[j], ub[j]
        if l == u: w(f" FX BND C{j} {float(l)!r}\n"); continue
        if not fin(l): w(f" MI BND C{j}\n")
        elif l: w(f" LO BND C{j} {float(l)!r}\n")
        if fin(u): w(f" UP BND C{j} {float(u)!r}\n")
        elif it[j]: w(f" PL BND C{j}\n")
    w("ENDATA\n"); o.close()
def pick(a, cap=10.0):
    """分ける列: 幅の小さい順に、増える非零の合計が cap × 元の非零 を越えないところまで。幅 1000 を越える列は LP が重くなりすぎるので道具では分けない"""
    w = np.round(a["ub"]) - np.round(a["lb"]); nz = np.diff(a["st"]); J = [int(j) for j in np.nonzero((a["integ"] > 0) & np.isfinite(a["lb"]) & np.isfinite(a["ub"]) & (w >= 2) & (w <= 1000))[0]]; J.sort(key=lambda j: (w[j], j)); s, out = 0, []
    for j in J:
        s += (nz[j] + 2) * w[j]
        if s > cap * max(len(a["v"]), 1) or s > 3e6: break  # 3e6 はこの Python の道具のメモリの都合
        out.append(j)
    return out
def build(a, arm, S):
    """(c, lb, ub, it, R, L, U, 強めた行の数)"""
    n = a["n"]; c, lb, ub, it = list(a["c"]), list(a["lb"]), list(a["ub"]), list(a["integ"]); R0 = rows_of(a); L, U = list(a["rl"]), list(a["ru"]); z, top = {}, {}
    for j in S:
        l, w = int(round(lb[j])), int(round(ub[j]) - round(lb[j])); z[j] = (l, range(len(c), len(c) + w)); c += [0.0] * w; lb += [0.0] * w; ub += [1.0] * w; it += [1] * w
    R = []; ns = 0; X = []
    for i, (cc, vv) in enumerate(R0):
        r = [(int(j), float(v)) for j, v in zip(cc, vv)]
        if arm == "str" and len(r) == 2:  # y (0-1) の側の値ごとに、x に許される範囲を求める
            for (x, p), (y, q) in (r, r[::-1]):
                if x not in z or not (it[y] and lb[y] == 0 and ub[y] == 1): continue
                l, Z = z[x]
                for yv in (0, 1):
                    bad = [k for k in range(len(Z) + 1) if not (L[i] - 1e-6 <= p * (l + k) + q * yv <= U[i] + 1e-6)]
                    # y = yv で禁じられる値の z の和 ≤ (1 − [y = yv])。値 0 (k = 0) は 1 − Σ z
                    if not bad: continue
                    s = -1.0 if yv == 0 else 1.0
                    if 0 in bad: g = set(range(1, len(Z) + 1)) - set(bad); X.append(([(Z[k - 1], -1.0) for k in g] + [(y, s)], -INF, 0.0 if yv == 1 else -1.0))
                    else: X.append(([(Z[k - 1], 1.0) for k in bad] + [(y, s)], -INF, 1.0 if yv == 1 else 0.0))
                    ns += 1
        if arm != "ext" and any(j in z for j, _ in r):
            q = []; off = 0.0
            for j, v in r:
                if j in z: l, Z = z[j]; q += [(Z[k], v * (k + 1)) for k in range(len(Z))]; off += v * l
                else: q.append((j, v))
            L[i] -= off; U[i] -= off; r = q
        R.append(r)
    off = a["off"]
    for j in S:
        l, Z = z[j]; R.append([(j, 1.0)] + [(Z[k], -float(k + 1)) for k in range(len(Z))]); L.append(float(l)); U.append(float(l)); R.append([(k, 1.0) for k in Z]); L.append(-INF); U.append(1.0)
        if arm != "ext":
            off += c[j] * l
            for k in range(len(Z)): c[Z[k]] = c[j] * (k + 1)
            c[j] = 0.0
    for r, l, u in X: R.append(r); L.append(l); U.append(u)
    return c, lb, ub, it, R, L, U, off, ns
def implied(a):
    """境界が無限の整数列に、行の活動量から出る境界を入れる (解は 1 つも失わない。1 巡だけ)"""
    J = set(int(j) for j in np.nonzero((a["integ"] > 0) & ~(np.isfinite(a["lb"]) & np.isfinite(a["ub"])))[0]); lb, ub = a["lb"], a["ub"]; k = 0
    if not J: return 0
    for i, (c, v) in enumerate(rows_of(a)):
        if not any(int(j) in J for j in c): continue
        lo = np.where(v > 0, v * lb[c], v * ub[c]); hi = np.where(v > 0, v * ub[c], v * lb[c])
        for t, j in enumerate(c):
            if int(j) not in J: continue
            m = np.arange(len(c)) != t; q = [(a["ru"][i] - lo[m].sum()) / v[t], (a["rl"][i] - hi[m].sum()) / v[t]]; u, l = q if v[t] > 0 else q[::-1]
            if np.isfinite(u) and np.floor(u + 1e-6) < ub[j]: ub[j] = np.floor(u + 1e-6)
            if np.isfinite(l) and np.ceil(l - 1e-6) > lb[j]: lb[j] = np.ceil(l - 1e-6)
    return sum(np.isfinite(lb[j]) and np.isfinite(ub[j]) for j in J)
def get(f):
    h = load(f); a = arrays(h); a["off"] = h.getLp().offset_; implied(a); return a
if __name__ == "__main__":
    a = get(sys.argv[1]); fr = sys.argv[3] == "fsub"
    if fr:  # 根の LP で小数の列だけを分ける
        sys.argv[3] = "sub"; h = load(sys.argv[1]); lp = h.getLp(); lp.integrality_ = []; h.passModel(lp); h.run(); x = np.array(h.getSolution().col_value); keep = np.abs(x - np.round(x)) > 1e-6
    S = pick(a, float(sys.argv[4]) if len(sys.argv) > 4 else 10.0); S = [j for j in S if not fr or keep[j]]; r = build(a, sys.argv[3], S); write(sys.argv[2], *r[:8]); print(len(S), "列を分けた、強めた行", r[8])

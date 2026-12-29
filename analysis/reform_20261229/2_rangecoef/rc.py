"""範囲・等式の行の係数の締めの 2 つの形 (README の 1 節)。z は分数で誤差なしに求める"""
import os, sys, numpy as np, highspy
from fractions import Fraction as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../bound18_20261229"); from mlib import arrays, rows_of, load
def width(a, gen):
    """締めてよい列: 整数で境界が整数、幅 1 (gen なら有限の幅 1 以上)"""
    w = a["ub"] - a["lb"]; f = np.isfinite(a["lb"]) & np.isfinite(a["ub"]) & (a["integ"] > 0) & (a["lb"] == np.round(a["lb"])) & (a["ub"] == np.round(a["ub"]))
    return f & (w >= 1) if gen else f & (w == 1)
def z_of(a, c, v, L, U):
    """(z_U, z_L)。辺か活動量が無限なら ±inf"""
    lo, up = a["lb"][c], a["ub"][c]; hi, mn = np.where(v > 0, up, lo), np.where(v > 0, lo, up); inf = float("inf")
    # 全部が整数で和が 2^53 未満なら、倍精度の内積に誤差は出ない (長い行を速くする)
    if np.all(np.isfinite(lo)) and np.all(np.isfinite(up)) and all(np.all(x == np.round(x)) for x in (v, lo, up)) and np.dot(np.abs(v), np.maximum(np.abs(lo), np.abs(up))) < 2.0**53:
        return (-inf if U == inf else F(float(np.dot(v, hi))) - F(float(U))), (-inf if L == -inf else F(float(L)) - F(float(np.dot(v, mn))))
    zU = -inf if U == inf else inf if not np.all(np.isfinite(hi)) else sum((F(float(x)) * F(float(y)) for x, y in zip(v, hi)), F(0)) - F(float(U))
    zL = -inf if L == -inf else inf if not np.all(np.isfinite(mn)) else F(float(L)) - sum((F(float(x)) * F(float(y)) for x, y in zip(v, mn)), F(0))
    return zU, zL
def tighten(a, c, v, L, U, z, ok):
    """係数の大きさを z までに。(係数, L, U, 縮めた数) を分数の計算の後で倍精度に丸めて返す"""
    n = [float(x) for x in v]; k = 0; l, u = (F(float(L)) if np.isfinite(L) else None), (F(float(U)) if np.isfinite(U) else None)
    for t in np.nonzero(ok[c] & (np.abs(v) > float(z)))[0]:
        d = abs(F(float(v[t]))) - z; lo, up = F(float(a["lb"][c[t]])), F(float(a["ub"][c[t]]))
        if d <= 0: continue
        k += 1; s = 1 if v[t] > 0 else -1; n[t] = float(s * z)
        if u is not None: u -= d * (up if s > 0 else -lo)
        if l is not None: l -= d * (lo if s > 0 else -up)
    return n, (L if l is None else float(l)), (U if u is None else float(u)), k
def scan(a, gen=False):
    """両側に辺のある行ごとに (種類, 行, 1 本の形, 分ける形)。当てはまる行だけ。数も返す"""
    ok = width(a, gen); R = rows_of(a); cnt = dict(range=0, eq=0, one_rows=0, one_coef=0, split_rows=0, split_coef=0, eq_rows=0, free_side=0); out = []
    for i, (c, v) in enumerate(R):
        L, U = a["rl"][i], a["ru"][i]
        if not (np.isfinite(L) and np.isfinite(U)) or len(c) < 2: continue
        eq = L == U; cnt["eq" if eq else "range"] += 1
        if not ok[c].any(): continue
        zU, zL = z_of(a, c, v, L, U); tol = 1e-6 * (1 + max(abs(L), abs(U))); mx = np.abs(v[ok[c]]).max()
        if min(zU, zL) <= 0: cnt["free_side"] += 1
        hit = lambda z: 0 < z < float("inf") and mx > float(z) + tol
        if eq: cnt["eq_rows"] += hit(max(zU, zL)) or hit(zU) or hit(zL); continue
        one = tighten(a, c, v, L, U, max(zU, zL), ok) if hit(max(zU, zL)) else None
        su = tighten(a, c, v, -np.inf, U, zU, ok) if hit(zU) else None; sl = tighten(a, c, v, L, np.inf, zL, ok) if hit(zL) else None
        if one: cnt["one_rows"] += 1; cnt["one_coef"] += one[3]
        if su or sl:
            cnt["split_rows"] += 1; cnt["split_coef"] += (su[3] if su else 0) + (sl[3] if sl else 0)
            v0 = [float(x) for x in v]; out.append((i, c, one, [su or (v0, -np.inf, U, 0), sl or (v0, L, np.inf, 0)]))
    return cnt, out
def pairs(a):
    """範囲の行 1 本に戻せるのに 2 本で残った組 (行 2 つの番号・列・1 本の形の係数・L・U) の並び (1 本の形で減らせる行の上限)。同じ列の並びで向きが逆の片側の行 2 本のうち、
    ある係数 g があって 2 本の大きさが min(g, z_U)・min(g, z_L)、締められない列では同じ大きさのもの。z は行だけから決まる (書き換えで変わらない)"""
    ok = width(a, True); d = {}; n = []
    for i, (c, v) in enumerate(rows_of(a)):
        L, U = a["rl"][i], a["ru"][i]
        if np.isfinite(L) == np.isfinite(U) or len(c) < 2: continue
        s, b = (1.0, U) if np.isfinite(U) else (-1.0, -L); w = s * v; hi = np.where(w > 0, a["ub"][c], a["lb"][c])
        if np.all(np.isfinite(hi)): d.setdefault(c.tobytes(), []).append((w, float(np.dot(w, hi) - b), ok[c], i, b, c))
    for q in d.values():
        used = set()
        for x in range(len(q) if len(q) <= 200 else 0):
            for y in range(x + 1, len(q)):
                (v, zv, o, i, bv, c), (w, zw, _, k, bw, _) = q[x], q[y]; r = 1.0
                if x in used or y in used or np.any(np.sign(v) != -np.sign(w)): continue
                f = np.nonzero(~o)[0]
                if len(f): r = abs(v[f[0]] / w[f[0]])
                p, s, zs = np.abs(v), np.abs(w) * r, zw * r; g = np.maximum(p, s); e = 1e-9 * (1 + g)
                if np.all(np.abs(p - np.where(o, np.minimum(g, zv), g)) <= e) and np.all(np.abs(s - np.where(o, np.minimum(g, zs), g)) <= e): 
                    # 1 本に戻した行: 大きさ g まで戻し、それぞれの右辺を締めの逆に動かす
                    used |= {x, y}; hv, hw = [np.where(t > 0, a["ub"][c], a["lb"][c]) for t in (v, w)]; G = np.sign(v) * g; n.append((i, k, c, G, -(bw * r + float(np.dot(-G - w * r, hw))), bv + float(np.dot(G - v, hv))))
    return n
def lp(h, repl=None, tl=20.0):
    """整数の条件を外した LP。repl: 行番号 → 置き換える行の並び"""
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("time_limit", tl); q = h.getLp(); q.integrality_ = []; g.passModel(q); inf = highspy.kHighsInf
    for i, c, rows in repl or []:
        g.changeRowBounds(int(i), -inf, inf)
        for v, L, U, _ in rows: g.addRow(max(L, -inf), min(U, inf), len(c), np.array(c, dtype=np.int32), np.array(v))
    g.run(); return g.getInfo().objective_function_value, g.modelStatusToString(g.getModelStatus()), round(g.getRunTime(), 2)

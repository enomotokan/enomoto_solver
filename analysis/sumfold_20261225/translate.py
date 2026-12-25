"""元の問題 (.o) の列で書いた戻した行を、前処理の記録 (.p.log) に沿って前処理の後の問題 (.p) の行に直す (本体に入れる案 (A) の診断)。

python translate.py 土台.o.mps 戻した行を足した.o.mps 前処理の後.p.mps 前処理の記録.p.log 出力.mps
  一次式の代入は正確に、平行列の併合は係数の比が合うときだけ正確に行う。書けない列は、行が緩む側の境界で置き換える (境界が無限なら行を捨てる)。
  最後に 1 行の JSON (正確・緩めた・捨てた行の数、根の LP の値: .o・.o+行・.p・.p+直した行)。
"""
import json, sys
import numpy as np, highspy
from pullback import read, relax, row, solve, INF


def translate(rows, log, plo, pup):
    """rows: [(dict 列→係数, 下限, 上限)]。返り値: [(dict, 下限, 上限) か None], 緩めたか"""
    D, steps = {}, []
    for l in log:
        t = l.split()
        if t[0] == 'D': D[int(t[1])] = float(t[2])
        elif t[0] == 'S': steps.append(('S', int(t[1]), float(t[2]), float(t[3]), float(t[4]), float(t[5]), [(int(a), float(b)) for a, b in (x.split(':') for x in t[6:])]))
        elif t[0] == 'P': steps.append(('P', int(t[1]), int(t[2]), float(t[3]), float(t[4]), float(t[5])))
        else: steps.append(('N', int(t[1]), float(t[2]), float(t[3])))
    out = []; soft = []
    by = {}   # 列 -> 行の集合 (代入で増える)
    R = []
    for i, (g, lo, up) in enumerate(rows):
        g = {j: a * D.get(j, 1.0) for j, a in g.items()}; R.append([g, lo, up, False])
        for j in g: by.setdefault(j, set()).add(i)
    def drop(i, j, l, u):
        # Σ + a x_j (x_j ∈ [l, u]) から a x_j を緩い側で除く
        r = R[i]; a = r[0].pop(j, 0.0)
        if a == 0.0: return
        mn, mx = (a * l, a * u) if a > 0 else (a * u, a * l); r[1] -= mx; r[2] -= mn; r[3] = True
    for s in steps:
        j = s[1]; hit = list(by.get(j, ())) if s[0] != 'P' else list(by.get(j, set()) | by.get(s[2], set()))
        for i in hit:
            r = R[i]; g = r[0]
            if s[0] == 'S':
                a = g.pop(j, 0.0)
                if a == 0.0: continue
                f = a / s[3]; r[1] -= f * s[2]; r[2] -= f * s[2]
                for k, b in s[6]: g[k] = g.get(k, 0.0) - f * b; by.setdefault(k, set()).add(i)
            elif s[0] == 'P':
                aj, ak = g.get(j, 0.0), g.get(s[2], 0.0)
                # ak x_k + aj x_j = ak z + (aj − s ak) x_j
                e = aj - s[3] * ak
                if abs(e) <= 1e-12 * max(abs(aj), abs(s[3] * ak)): g.pop(j, None)
                else: g[j] = e; drop(i, j, s[4], s[5])
            else: drop(i, j, s[2], s[3])
    for g, lo, up, sf in R:
        h = {}
        for j, a in g.items():
            if plo[j] == pup[j]: lo -= a * plo[j]; up -= a * plo[j]
            elif abs(a) > 1e-11: h[j] = a
            elif a != 0.0: mn, mx = min(a * plo[j], a * pup[j]), max(a * plo[j], a * pup[j]); lo -= mx; up -= mn
        lo = lo if np.isfinite(lo) and abs(lo) < INF else -np.inf; up = up if np.isfinite(up) and abs(up) < INF else np.inf
        out.append((h, lo, up) if h and (lo > -np.inf or up < np.inf) else None); soft.append(sf)
    return out, soft


def rows_of(B, P):
    lp = P.getLp(); return [(dict(zip(map(int, ix), map(float, v))), lp.row_lower_[i], lp.row_upper_[i]) for i in range(B.getNumRow(), P.getNumRow()) for ix, v in [row(P, i)]]


if __name__ == '__main__':
    fo, fq, fp, fl, out = sys.argv[1:6]; O, Q, P = read(fo), read(fq), read(fp); lp = P.getLp()
    R = [(g, a if a > -INF else -np.inf, b if b < INF else np.inf) for g, a, b in rows_of(O, Q)]
    T, soft = translate(R, open(fl), np.array(lp.col_lower_), np.array(lp.col_upper_)); r = dict(rows=len(R), none=sum(t is None for t in T), relaxed=sum(s and t is not None for s, t in zip(soft, T)))
    r['nnz'] = sum(len(t[0]) for t in T if t); r['nnz_o'] = sum(len(g) for g, _, _ in R); r['base_nnz'] = P.getNumNz()
    X = relax(read(fp)); r['p'] = solve(X)
    for t in T:
        if t is None: continue
        ix = np.array(sorted(t[0]), dtype=np.int32); v = np.array([t[0][int(j)] for j in ix]); a = t[1] if t[1] > -np.inf else -highspy.kHighsInf; b = t[2] if t[2] < np.inf else highspy.kHighsInf
        for h in (P, X): h.addRow(a, b, len(ix), ix, v)
    r['p_plus'] = solve(X); r['o_plus'] = solve(relax(Q))[0]; P.writeModel(out); print(json.dumps(r))

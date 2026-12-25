"""「ほぼ同じ」列・行もまとめる粗い畳み (診断。既定の道筋は変えない)。

python coarse.py 出力.jsonl 書き出しの置き場 粗さ,粗さ,... MPS ...
  MPS ごと、粗さ ε ごとに、係数を相対 ε で丸めて色の細分化 (DRCR と同じ形) を行い、粗い畳みを作る。列・行の減りと、
  粗い畳みの LP の値・元の LP の値 (どちらも HiGHS、最小化の形) を 1 行に書く。和を整数にした畳み (MIP) は
  <書き出しの置き場>/<名前>.c<ε>.mps に書き、短く解くのは別の台本 (bounds.py --one) に任せる。

粗い畳みが元の問題の緩和になる理由 (x' = x − l ≥ 0 に移した後):
  - 行の組 R は足し合わせる: Σ_{i∈R} lo_i ≤ Σ_{i∈R} a_i x' ≤ Σ_{i∈R} up_i (双対の側では、組の中の乗数を等しく置くこと)。
  - 列の組 Q の和 y_Q = Σ_{j∈Q} x'_j。x' ≥ 0 なので、組の和の行の係数 a_Rj について
      Σ_j a_Rj x'_j ≤ Σ_Q (max_{j∈Q} a_Rj) y_Q  … ≥ の側はこれで妥当、
      Σ_j a_Rj x'_j ≥ Σ_Q (min_{j∈Q} a_Rj) y_Q  … ≤ の側はこれで妥当。
    目的 (最小化) は Σ_Q (min_{j∈Q} c_j) y_Q ≤ c x'。上限は y_Q ≤ Σ u'_j。
  - 組の全員が整数列で移す量 l_j も整数なら y_Q は整数。
  下限が −∞ で上限が有限の列は x' = u − x と向きを変えて同じ形にする。両側とも無限の列は 1 列だけの組にする (係数はそのまま)。
  粗さ 0 (丸めなし) で等分割になれば、粗い畳みの LP の値は元の LP の値と同じになる (確かめに使う)。
"""
import json, math, os, sys
import numpy as np
import highspy

INF = highspy.kHighsInf


def load(path):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(path); lp = h.getLp()
    a = lp.a_matrix_
    if a.format_ != highspy.MatrixFormat.kColwise: raise SystemExit('列ごとの形でない')
    n, m = lp.num_col_, lp.num_row_
    st = np.array(a.start_, dtype=np.int64); ri = np.array(a.index_, dtype=np.int64); v = np.array(a.value_, dtype=float)
    cj = np.repeat(np.arange(n), np.diff(st))
    s = -1.0 if lp.sense_ == highspy.ObjSense.kMaximize else 1.0
    c = s * np.array(lp.col_cost_, dtype=float)
    integ = np.array([int(t) for t in lp.integrality_], dtype=np.int64) if len(lp.integrality_) else np.zeros(n, dtype=np.int64)
    return dict(n=n, m=m, col=cj, row=ri, val=v, c=c, off=s * lp.offset_, lo=np.array(lp.col_lower_, float), up=np.array(lp.col_upper_, float),
                rlo=np.array(lp.row_lower_, float), rup=np.array(lp.row_upper_, float), isint=integ != 0, sign=s)


def shift(P):
    """x' ≥ 0 の形に移す。返すのは (向き σ_j, 移す量 δ_j, 自由な列か): x = δ + σ x'。"""
    lo, up = P['lo'], P['up']
    free = (lo <= -INF) & (up >= INF)
    flip = (lo <= -INF) & (up < INF)
    sg = np.where(flip, -1.0, 1.0); d = np.where(flip, up, np.where(free, 0.0, lo))
    return sg, d, free


def quant(x, eps):
    """相対 ε の丸め。0 は 0、符号は保つ。"""
    ax = np.abs(x); z = ax < 1e-12
    k = np.floor(np.log(np.where(z, 1.0, ax)) / math.log1p(max(eps, 1e-9)))
    return np.where(z, 0, np.sign(x) * (k + 1)).astype(np.int64)


def mix(a, b):
    """2 つの整数列を 64 ビットの値に混ぜる (順に依らない和をとるための素材)。"""
    x = (a.astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15)) ^ (b.astype(np.uint64) + np.uint64(0x632BE59BD9B4E019))
    x ^= x >> np.uint64(31); x *= np.uint64(0xBF58476D1CE4E5B9); x ^= x >> np.uint64(29)
    return x


def relabel(*keys):
    k = np.stack([np.asarray(t, dtype=np.int64) if t.dtype != np.uint64 else t.view(np.int64) for t in keys], 1)
    _, lab = np.unique(k, axis=0, return_inverse=True)
    return lab.reshape(-1)


def refine(col, row, val, ccol0, rcol0, n, m, eps, iters=100):
    """係数の和を相対 ε で丸めた色の細分化。返すのは (列の色, 行の色, 回数)。"""
    cc, rc = ccol0.copy(), rcol0.copy()
    for it in range(iters):
        # 列 j の印: 行の色 R ごとの Σ_{i∈R} a_ij を丸めたもの
        def sig(own, other, own_n, other_lab):
            key = own * (other_lab.max() + 1) + other_lab
            u, inv = np.unique(key, return_inverse=True)
            s = np.zeros(len(u)); np.add.at(s, inv, val)
            o = u // (other_lab.max() + 1); ol = u % (other_lab.max() + 1)
            hsh = np.zeros(own_n, dtype=np.uint64)
            np.add.at(hsh, o, mix(ol, quant(s, eps)))
            return hsh
        nc = relabel(cc, sig(col, row, n, rc[row]))
        nr = relabel(rc, sig(row, col, m, nc[col]))
        if nc.max() == cc.max() and nr.max() == rc.max(): return nc, nr, it + 1
        cc, rc = nc, nr
    return cc, rc, iters


def coarse(P, eps, cc0=None):
    """cc0 を渡すと、それも初めの列の色に混ぜる (段階的な細分で使う)。"""
    n, m = P['n'], P['m']
    sg, d, free = shift(P)
    val = P['val'] * sg[P['col']]
    rsh = np.zeros(m); np.add.at(rsh, P['row'], P['val'] * d[P['col']])
    rlo = np.where(P['rlo'] > -INF, P['rlo'] - rsh, -INF); rup = np.where(P['rup'] < INF, P['rup'] - rsh, INF)
    c = P['c'] * sg; off = P['off'] + float(P['c'] @ d)
    upx = np.where(free, INF, np.where(sg < 0, P['up'] - P['lo'], P['up'] - P['lo']))
    upx = np.where(np.isfinite(upx), upx, INF)
    isint = P['isint'] & (np.abs(d - np.round(d)) < 1e-9)
    # 初めの色: 列は (整数か, 自由か (自由な列は 1 列ずつ), 目的・上限の丸め)、行は (両側の有限さ、両側の丸め)
    e0 = max(eps, 1e-9)
    ccol0 = relabel(isint.astype(np.int64), np.where(free, np.arange(n) + 1, 0), quant(c, e0), quant(np.where(np.isfinite(upx), upx, 0), e0), np.isfinite(upx).astype(np.int64))
    rcol0 = relabel(np.isfinite(rlo).astype(np.int64), np.isfinite(rup).astype(np.int64), quant(np.where(np.isfinite(rlo), rlo, 0), e0), quant(np.where(np.isfinite(rup), rup, 0), e0))
    if cc0 is not None: ccol0 = relabel(ccol0, np.asarray(cc0, dtype=np.int64))
    keep = np.isfinite(rlo) | np.isfinite(rup)
    cc, rc, it = refine(P['col'], P['row'], val, ccol0, rcol0, n, m, eps)
    Q, R = cc.max() + 1, rc.max() + 1
    # 行の組 R ごとの和の行の係数 a_Rj
    kr = rc[P['row']]; key = kr * n + P['col']
    u, inv = np.unique(key, return_inverse=True); s = np.zeros(len(u)); np.add.at(s, inv, val)
    ur, uj = u // n, u % n; uq = cc[uj]
    # 組 (R, Q) ごとの最大・最小 (組の中で a_Rj が 0 の列があれば 0 も入れる)
    k2 = ur * Q + uq
    u2, inv2 = np.unique(k2, return_inverse=True)
    mx = np.full(len(u2), -np.inf); mn = np.full(len(u2), np.inf)
    np.maximum.at(mx, inv2, s); np.minimum.at(mn, inv2, s)
    cnt = np.zeros(len(u2), dtype=np.int64); np.add.at(cnt, inv2, 1)
    qsize = np.bincount(cc, minlength=Q)
    part = cnt < qsize[u2 % Q]
    mx = np.where(part, np.maximum(mx, 0), mx); mn = np.where(part, np.minimum(mn, 0), mn)
    R2, Q2 = u2 // Q, u2 % Q
    Rlo = np.zeros(R); Rup = np.zeros(R); np.add.at(Rlo, rc, np.where(keep, rlo, 0)); np.add.at(Rup, rc, np.where(keep, rup, 0))
    rfin_lo = np.ones(R, bool); rfin_up = np.ones(R, bool)
    np.logical_and.at(rfin_lo, rc, np.isfinite(rlo)); np.logical_and.at(rfin_up, rc, np.isfinite(rup))
    rkeep = np.zeros(R, bool); np.logical_or.at(rkeep, rc, keep)
    exact = np.ones(R, bool); np.logical_and.at(exact, R2, np.abs(mx - mn) <= 1e-12 * (1 + np.abs(mx)))
    # 書き出す行: 係数が組の中で同じなら両側を 1 行、違えば ≥ の側は最大・≤ の側は最小で 2 行
    rows = []  # (係数の配列の添字, 'max'|'min', lo, up)
    for r in range(R):
        if not rkeep[r]: continue
        lo_ = Rlo[r] if rfin_lo[r] else -INF; up_ = Rup[r] if rfin_up[r] else INF
        if exact[r]: rows.append((r, 'max', lo_, up_))
        else:
            if lo_ > -INF: rows.append((r, 'max', lo_, INF))
            if up_ < INF: rows.append((r, 'min', -INF, up_))
    # 列の組
    qc = np.full(Q, np.inf); np.minimum.at(qc, cc, c)
    qup = np.zeros(Q); np.add.at(qup, cc, np.where(np.isfinite(upx), upx, 0)); qinf = np.zeros(Q, bool); np.logical_or.at(qinf, cc, ~np.isfinite(upx))
    qup = np.where(qinf, INF, qup)
    qint = np.ones(Q, bool); np.logical_and.at(qint, cc, isint)
    qfree = np.zeros(Q, bool); np.logical_or.at(qfree, cc, free)
    qlo = np.where(qfree, -INF, 0.0)
    # 行列 (行ごと) を作る
    order = np.argsort(R2, kind='stable'); R2s, Q2s, mxs, mns = R2[order], Q2[order], mx[order], mn[order]
    bnd = np.searchsorted(R2s, np.arange(R + 1))
    ri, ci, vi, lo_l, up_l = [], [], [], [], []
    for k, (r, w, lo_, up_) in enumerate(rows):
        a, b = bnd[r], bnd[r + 1]; vv = (mxs if w == 'max' else mns)[a:b]; nz = vv != 0
        ri.append(np.full(nz.sum(), k)); ci.append(Q2s[a:b][nz]); vi.append(vv[nz]); lo_l.append(lo_); up_l.append(up_)
    ri = np.concatenate(ri) if ri else np.zeros(0, np.int64); ci = np.concatenate(ci) if ci else np.zeros(0, np.int64); vi = np.concatenate(vi) if vi else np.zeros(0)
    return dict(Q=Q, R=R, rows=len(rows), it=it, exact_rows=int(exact[rkeep].sum()), c=qc, off=off, lo=qlo, up=qup, isint=qint,
                ri=ri, ci=ci, vi=vi, rlo=np.array(lo_l), rup=np.array(up_l), cc=cc, sg=sg, d=d, n_free_cols=int(((P['up'] - P['lo']) > 0).sum()))


def build(C, integer):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1)
    lp = highspy.HighsLp(); lp.num_col_ = int(C['Q']); lp.num_row_ = int(C['rows'])
    lp.col_cost_ = C['c']; lp.col_lower_ = C['lo']; lp.col_upper_ = C['up']; lp.row_lower_ = C['rlo']; lp.row_upper_ = C['rup']; lp.offset_ = C['off']
    o = np.lexsort((C['ri'], C['ci']))
    st = np.searchsorted(C['ci'][o], np.arange(C['Q'] + 1))
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise; lp.a_matrix_.start_ = st; lp.a_matrix_.index_ = C['ri'][o]; lp.a_matrix_.value_ = C['vi'][o]
    lp.a_matrix_.num_col_ = int(C['Q']); lp.a_matrix_.num_row_ = int(C['rows'])
    if integer: lp.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in C['isint']]
    h.passModel(lp)
    return h


def lpval(h, tl=300):
    h.setOptionValue('time_limit', float(tl)); h.setOptionValue('solve_relaxation', True); h.run()
    st = h.modelStatusToString(h.getModelStatus())
    return st, (h.getInfo().objective_function_value if st == 'Optimal' else None)


if __name__ == '__main__':
    out, dd = sys.argv[1], sys.argv[2]; epss = [float(e) for e in sys.argv[3].split(',')]
    os.makedirs(dd, exist_ok=True)
    done = {(r['name'], r['eps']) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
    import time
    for f in sys.argv[4:]:
        name = os.path.basename(f).split('.mps')[0]
        if all((name, e) in done for e in epss): continue
        P = load(f)
        h0 = highspy.Highs(); h0.setOptionValue('output_flag', False); h0.setOptionValue('threads', 1); h0.readModel(f)
        if P['sign'] < 0: h0.changeObjectiveSense(highspy.ObjSense.kMinimize); h0.changeColsCost(P['n'], np.arange(P['n'], dtype=np.int32), P['c'])
        t = time.perf_counter(); st0, v0 = lpval(h0); t0 = time.perf_counter() - t
        if v0 is not None and P['sign'] < 0: v0 = v0 - h0.getLp().offset_ + P['off']  # 目的の定数も最小化の向きにそろえる
        for e in epss:
            if (name, e) in done: continue
            t = time.perf_counter(); C = coarse(P, e); tf = time.perf_counter() - t
            h = build(C, False); t = time.perf_counter(); st, v = lpval(h); t1 = time.perf_counter() - t
            g = f'{dd}/{name}.c{e:g}.mps'
            hi = build(C, True); hi.writeModel(g)
            bad = v is not None and v0 is not None and v > v0 + 1e-6 * (1 + abs(v0))
            r = dict(name=name, eps=e, n=P['n'], m=P['m'], nfree=C['n_free_cols'], Q=int(C['Q']), R=int(C['R']), rows=C['rows'], exact_rows=C['exact_rows'],
                     iters=C['it'], nint=int(C['isint'].sum()), lp0=v0, lp0_st=st0, lp0_t=round(t0, 2), lp=v, lp_st=st, lp_t=round(t1, 2), fold_t=round(tf, 2),
                     over=bad, mps=g)
            with open(out, 'a') as hh: hh.write(json.dumps(r) + '\n')
            print(json.dumps(r), flush=True)

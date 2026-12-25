"""共通: 前処理の後の問題 (dwscan_20261211/dump.py の書き出し) を読み、つなぐ行の候補ごとにブロックを組に分ける。"""
import os, sys, time
from itertools import combinations
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "dwscan_20261211"))
import scan as S  # noqa: E402

U = np.uint64


def load(p):
    """clean した問題 Q。固定列・空の列の寄与を左右辺と定数項に移し、値を元の (最小化の) 問題と同じにする。"""
    # DWAGG_ORIG があれば、前処理をしない元の問題を読む (verify.py 用)
    P = S.read_mps(S.WT / ".miplib_cache" / f"{p}.mps" if os.environ.get("DWAGG_ORIG") else S.PRE / f"{p}.mps.gz")
    Q = S.clean(P)
    fixed = P["lb"] == P["ub"]
    off = P["offset"] + float((P["cost"][fixed] * P["lb"][fixed]).sum())
    nzf = fixed[P["ci"]]
    shift = np.zeros(P["m"])
    np.add.at(shift, P["ri"][nzf], P["va"][nzf] * P["lb"][P["ci"][nzf]])
    inrow = np.zeros(P["n"], bool); inrow[P["ci"][~nzf]] = True
    for j in np.nonzero(~fixed & ~inrow)[0]:
        c = P["cost"][j]
        if c != 0:
            off += c * (P["lb"][j] if c > 0 else P["ub"][j])
    Q["rl"] = Q["rl"] - shift[Q["rowidx"]]; Q["ru"] = Q["ru"] - shift[Q["rowidx"]]
    Q["offset"] = off
    return Q


def blocks(Q, LR):
    """つなぐ行 LR を除いた連結成分: (行のブロック番号 (つなぐ行は -1), 列のブロック番号 (主問題だけの列は -1), 数)"""
    m, n, ri, ci = Q["m"], Q["n"], Q["ri"], Q["ci"]
    keep = ~LR[ri]
    lab = S.components(m + n, ri[keep], m + ci[keep])
    colin = np.zeros(n, bool); colin[ci[keep]] = True
    ub = np.unique(lab[:m][~LR])
    rb = np.full(m, -1); rb[~LR] = np.searchsorted(ub, lab[:m][~LR])
    cb = np.full(n, -1); cb[colin] = np.searchsorted(ub, lab[m:][colin])
    return rb, cb, len(ub)


def colors(Q, rb, cb, full):
    """色の細分化 (列の色, 行の色)。full なら費用とつなぐ行での係数も入れる (= 集約できる)。違えば実行可能集合だけ。"""
    m, n, ri, ci, va = Q["m"], Q["n"], Q["ri"], Q["ci"], Q["va"]
    M, F = S._mix, S._fh
    with np.errstate(over="ignore"):
        hv = F(va)
        cc = M(M(F(Q["lb"]) + U(1)) ^ M(F(Q["ub"]) + U(2)) ^ Q["isint"].astype(U))
        if full:
            inl = rb[ri] < 0
            add = np.zeros(n, U); np.add.at(add, ci[inl], M(ri[inl].astype(U) * U(1000003) ^ hv[inl]))
            cc = M(cc ^ F(Q["cost"]) ^ add)
        rc = M(F(Q["rl"]) ^ M(F(Q["ru"]) + U(3)))
        keep = rb[ri] >= 0
        r, c, h = ri[keep], ci[keep], hv[keep]
        for _ in range(4):
            a = np.zeros(n, U); np.add.at(a, c, M(rc[r] ^ h))
            b = np.zeros(m, U); np.add.at(b, r, M(cc[c] ^ h ^ U(77)))
            cc = M(cc ^ a); rc = M(rc ^ b)
    return cc, rc


def groups(Q, rb, cb, nb, full):
    cc, rc = colors(Q, rb, cb, full)
    with np.errstate(over="ignore"):
        sig = np.zeros(nb, U)
        a = rb >= 0; np.add.at(sig, rb[a], S._mix(rc[a] ^ U(5)))
        a = cb >= 0; np.add.at(sig, cb[a], S._mix(cc[a] ^ U(9)))
    _, g = np.unique(sig, return_inverse=True)
    return g


def link_candidates(Q, budget=120.0):
    """つなぐ行の候補 (名前, bool の配列)。行の型・非零の数・型と非零の数の組の、種類の組み合わせ。"""
    cl = S.row_classes(Q, False)
    kind = np.array(Q["_kind"]); cnt = np.bincount(Q["ri"], minlength=Q["m"])
    lab = np.array([f"{k}/{c}" for k, c in zip(kind, cnt)])
    v, inv, c = np.unique(lab, return_inverse=True, return_counts=True)
    if len(v) >= 2:
        big = np.argsort(-c)[:8]; m2 = np.full(len(v), 8); m2[big] = np.arange(len(big))
        names = [str(v[b]) for b in big] + (["other"] if len(v) > 8 else [])
        cl["typenz"] = (names, m2[inv])
    t0 = time.time(); seen = set()
    for key, (names, inv) in cl.items():
        K = len(names)
        for s in range(1, K):
            for C in combinations(range(K), s):
                if time.time() - t0 > budget:
                    return
                LR = np.isin(inv, C)
                if LR.mean() > 0.5:
                    continue
                h = hash(LR.tobytes())
                if h in seen:
                    continue
                seen.add(h)
                yield f"{key}:" + "+".join(names[x] for x in C), LR


# ブロックの行がこの型だけなら、1 行なら凸包 = LP (DW の下界は上がらない)
EASY = {"setppc=", "setppc<", "cardinality=", "cardinality<", "varbound=", "varbound<", "continuous=", "continuous<", "singleton<", "singleton="}


def describe(Q, LR):
    rb, cb, nb = blocks(Q, LR)
    if nb < 2:
        return None
    ri = Q["ri"]; nnz = len(ri)
    inb = rb[ri] >= 0
    nz = np.bincount(rb[ri[inb]], minlength=nb)
    nr = np.bincount(rb[rb >= 0], minlength=nb); nc = np.bincount(cb[cb >= 0], minlength=nb)
    if nz.sum() < 0.5 * nnz or nz.max() > 0.9 * nnz:
        return None
    g = groups(Q, rb, cb, nb, False)
    sz = np.bincount(g)[g]
    kind = np.array(Q["_kind"])
    hard = np.zeros(nb, bool)
    a = np.nonzero(rb >= 0)[0]
    np.logical_or.at(hard, rb[a], ~np.isin(kind[a], list(EASY)))
    hard |= nr >= 2
    same = (sz >= 2) & hard  # 仲間がいて、下界が上がりうるブロック
    gf = groups(Q, rb, cb, nb, True)
    v, c = np.unique(kind[rb >= 0], return_counts=True); o = np.argsort(-c)[:4]
    area = float((nr.astype(float) * nc).sum()) + LR.sum() * float(Q["n"])
    return dict(nblocks=int(nb), link_rows=int(LR.sum()), link_frac=round(float(LR.mean()), 4), master_cols=int((cb < 0).sum()),
                same_nz=round(float(nz[same].sum() / nnz), 4), same_blocks=int(same.sum()), feas_groups=int(len(np.unique(g))),
                feas_top=sorted(np.bincount(g).tolist(), reverse=True)[:5], agg_blocks=int(len(np.unique(gf))),
                blk_rows=[int(nr.min()), int(np.median(nr)), int(nr.max())], blk_cols=[int(nc.min()), int(np.median(nc)), int(nc.max())],
                largest_nz=round(float(nz.max() / nnz), 4), kinds={str(v[i]): round(float(c[i] / c.sum()), 2) for i in o},
                white=round(1 - area / (float(Q["m"]) * Q["n"]), 4))

"""DWSCAN の 2 段目: 行列を「つなぐ行・つなぐ列 + ブロックの角型」に分け、Dantzig–Wolfe (DW) 分解に向く構造を数える。

GCG (SCIP の汎用の分枝価格法) の検出の考え方に沿う (解き方は変えない。調べるだけ):
- consclass 型: 行を種類 (集合分割・ナップサックなどの型、非零の数、名前から数字を除いたもの) に分け、種類の組み合わせをつなぐ行として
  除き、残りの連結成分をブロックにする。
- 分割型 (GCG の hmetis に当たる): 行と列を頂点、非零を辺とする 2 部グラフを METIS (ENOMOTO が使う metis-sys の libmetis.a を
  共有ライブラリにしたもの) で k 個に分け、切られた辺を (1) 行で覆う (つなぐ行だけ)、(2) 列で覆う (つなぐ列だけ)、
  (3) 行と列で覆う (二段の角型) の 3 通りに直す。
- 評価は GCG の max white (行列の面積のうちブロックにも縁にも入らない白い割合)。2 ブロック以上で、非零の半分以上がブロックに入り
  最大のブロックが非零の 9 割以下の候補のうち、白が最大のものを採る (候補の一覧も cands に残す)。
- 同じ形のブロック: 採った分解の各ブロックを、色の細分化 (Weisfeiler–Lehman の 3 回、費用・境界・整数・係数・つなぐ行/列での係数を含む)
  の指紋で組に分ける (同じ指紋 = 同一の部分問題とみなす。GCG の集約 (aggregation) に当たる型)。

使い方: python analysis/dwscan_20261211/scan.py pre|orig [問題 ...]
  pre  = 前処理の後の行列 (dump.py の書き出し、/home/user/dwscan_pre/<問題>.mps.gz)
  orig = 元の行列 (.miplib_cache/<問題>.mps、行の名前の種類も使う)
結果は scan_<pre|orig>.jsonl に追記 (済んだ問題は飛ばす)。
"""
import ctypes, gzip, json, os, re, sys, time
from itertools import combinations
from pathlib import Path

import numpy as np

WT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PRE = Path(os.environ.get("DWSCAN_PRE", "/home/user/dwscan_pre"))
LIBMETIS = os.environ.get("DWSCAN_LIBMETIS", "/home/user/dwscan_pre/libmetis_es.so")

# ---------------------------------------------------------------- MPS
def read_mps(path):
    """自由 MPS を読む。戻り値: dict (行の名前・型・左右辺、列の費用・境界・整数、非零 (行, 列, 係数))。"""
    op = gzip.open if str(path).endswith(".gz") else open
    rname, rtype, rid = [], [], {}
    obj = None
    cname, cid, cint, cost = [], {}, [], []
    ri, ci, va = [], [], []
    rhs = {}
    rng = {}
    bnd = {}
    sec = None
    integer = False
    objrhs = 0.0
    with op(path, "rt") as f:
        for line in f:
            if not line.strip() or line[0] == "*":
                continue
            if line[0] not in " \t":
                w = line.split()
                sec = w[0]
                continue
            w = line.split()
            if sec == "ROWS":
                t, nm = w[0], w[1]
                if t == "N":
                    if obj is None:
                        obj = nm
                    continue
                rid[nm] = len(rname)
                rname.append(nm)
                rtype.append(t)
            elif sec == "COLUMNS":
                if len(w) >= 3 and w[1] == "'MARKER'":
                    integer = "'INTORG'" in w[2]
                    continue
                c = w[0]
                j = cid.get(c)
                if j is None:
                    j = cid[c] = len(cname)
                    cname.append(c)
                    cint.append(integer)
                    cost.append(0.0)
                for k in range(1, len(w) - 1, 2):
                    r, v = w[k], float(w[k + 1])
                    if r == obj:
                        cost[j] = v
                    else:
                        i = rid.get(r)
                        if i is not None and v != 0.0:
                            ri.append(i); ci.append(j); va.append(v)
            elif sec == "RHS":
                ws = w[1:] if len(w) % 2 == 1 else w
                for k in range(0, len(ws) - 1, 2):
                    if ws[k] in rid:
                        rhs[rid[ws[k]]] = float(ws[k + 1])
                    elif ws[k] == obj:
                        objrhs = float(ws[k + 1])  # 目的の行の右辺 = -定数項
            elif sec == "RANGES":
                ws = w[1:] if len(w) % 2 == 1 else w
                for k in range(0, len(ws) - 1, 2):
                    if ws[k] in rid:
                        rng[rid[ws[k]]] = float(ws[k + 1])
            elif sec == "BOUNDS":
                t = w[0]
                c = w[2] if len(w) >= 3 and w[2] in cid else w[1] if w[1] in cid else None
                if c is None:
                    continue
                j = cid[c]
                v = float(w[-1]) if t not in ("FR", "MI", "PL", "BV") else None
                lo, up = bnd.get(j, (None, None))
                if t == "UP": up = v
                elif t == "LO": lo = v
                elif t == "FX": lo = up = v
                elif t == "FR": lo, up = -np.inf, np.inf
                elif t == "MI": lo = -np.inf
                elif t == "PL": up = np.inf
                elif t == "BV": lo, up = 0.0, 1.0; cint[j] = True
                elif t == "LI": lo = v; cint[j] = True
                elif t == "UI": up = v; cint[j] = True
                bnd[j] = (lo, up)
    m, n = len(rname), len(cname)
    lb = np.zeros(n); ub = np.full(n, np.inf)
    isint = np.array(cint, dtype=bool)
    for j in range(n):
        if isint[j] and j not in bnd:
            ub[j] = np.inf  # MIPLIB は整数列の上界を書く。書かなければ無限 (古い慣習の 1 は使わない)
    for j, (lo, up) in bnd.items():
        if lo is not None: lb[j] = lo
        if up is not None:
            ub[j] = up
            if up < 0 and lo is None: lb[j] = -np.inf
    rl = np.full(m, -np.inf); ru = np.full(m, np.inf)
    for i in range(m):
        b = rhs.get(i, 0.0); t = rtype[i]
        if t == "E": rl[i] = ru[i] = b
        elif t == "L": ru[i] = b
        elif t == "G": rl[i] = b
        if i in rng:
            R = rng[i]
            if t == "L": rl[i] = b - abs(R)
            elif t == "G": ru[i] = b + abs(R)
            elif t == "E":
                if R > 0: ru[i] = b + R
                else: rl[i] = b + R
    return dict(m=m, n=n, rname=rname, rl=rl, ru=ru, cost=np.array(cost), lb=lb, ub=ub, isint=isint, offset=-objrhs,
                ri=np.array(ri, dtype=np.int64), ci=np.array(ci, dtype=np.int64), va=np.array(va))


def clean(P):
    """固定した列と空の行を除き、行・列を詰め直す。"""
    keepc = ~(P["lb"] == P["ub"])
    nz = keepc[P["ci"]]
    ri, ci, va = P["ri"][nz], P["ci"][nz], P["va"][nz]
    keepr = np.zeros(P["m"], bool); keepr[ri] = True
    keepc2 = np.zeros(P["n"], bool); keepc2[ci] = True  # 行に現れない列 (費用だけ) も除く (分解に関わらない)
    rmap = np.cumsum(keepr) - 1; cmap = np.cumsum(keepc2) - 1
    Q = dict(m=int(keepr.sum()), n=int(keepc2.sum()), ri=rmap[ri], ci=cmap[ci], va=va,
             rl=P["rl"][keepr], ru=P["ru"][keepr], rname=[nm for nm, k in zip(P["rname"], keepr) if k],
             cost=P["cost"][keepc2], lb=P["lb"][keepc2], ub=P["ub"][keepc2], isint=P["isint"][keepc2])
    Q["removed_fixed_cols"] = int((~keepc).sum()); Q["removed_rows"] = int((~keepr).sum())
    Q["colidx"] = np.nonzero(keepc2)[0]
    Q["rowidx"] = np.nonzero(keepr)[0]  # 詰めた行の元の番号  # 詰めた列の元の番号 (rowdw.py で群の生成元と突き合わせる)
    return Q

# ---------------------------------------------------------------- 連結成分 (Shiloach–Vishkin 型の繋ぎと飛び越し、numpy)
def components(N, u, v):
    lab = np.arange(N, dtype=np.int64)
    if len(u) == 0:
        return lab
    while True:
        lu, lv = lab[u], lab[v]
        d = lu != lv
        if not d.any():
            break
        lu, lv = lu[d], lv[d]
        hi, lo = np.maximum(lu, lv), np.minimum(lu, lv)
        np.minimum.at(lab, hi, lo)
        while True:
            nl = lab[lab]
            if np.array_equal(nl, lab):
                break
            lab = nl
    return lab

# ---------------------------------------------------------------- 分解の評価
def evaluate(Q, LR, LC, want_blocks=False):
    """つなぐ行 LR・つなぐ列 LC (bool) からブロックを作り、数を返す。"""
    m, n = Q["m"], Q["n"]
    ri, ci = Q["ri"], Q["ci"]
    keep = ~LR[ri] & ~LC[ci]
    r, c = ri[keep], ci[keep]
    rowin = np.zeros(m, bool); rowin[r] = True
    colin = np.zeros(n, bool); colin[c] = True
    LR2 = LR | (~rowin)          # 残りの非零がない行 (つなぐ列だけを含む行) もつなぐ行に入れる
    master = (~LC) & (~colin)    # つなぐ行にだけ現れる列 (主問題だけの列)
    lab = components(m + n, r, m + c)
    rb = lab[:m][~LR2]; cb = lab[m:][colin]
    ub_, inv = np.unique(np.concatenate([rb, cb]), return_inverse=True)
    nb = len(ub_)
    nr = np.bincount(inv[:len(rb)], minlength=nb); nc = np.bincount(inv[len(rb):], minlength=nb)
    nlr, nlc = int(LR2.sum()), int(LC.sum())
    area_blocks = float((nr.astype(float) * nc).sum())
    area_border = nlr * float(n) + nlc * float(m) - nlr * float(nlc)
    white = 1.0 - (area_blocks + area_border) / (float(m) * float(n))
    out = dict(nblocks=int(nb), link_rows=nlr, link_cols=nlc, master_cols=int(master.sum()),
               link_rows_frac=nlr / m, link_cols_frac=nlc / n, white=white)
    if nb:
        out["blk_rows"] = [int(x) for x in (nr.min(), np.median(nr), nr.max())]
        out["blk_cols"] = [int(x) for x in (nc.min(), np.median(nc), nc.max())]
        # 非零のうち最大のブロックに入る割合
        rlab = lab[r]
        bid = np.searchsorted(ub_, rlab)
        nzc = np.bincount(bid, minlength=nb)
        out["nz_in_blocks"] = float(len(r) / len(ri))
        out["nz_largest_block"] = float(nzc.max() / len(ri))
    if want_blocks:
        out["_lab"] = lab; out["_LR"] = LR2; out["_LC"] = LC; out["_ub"] = ub_
    return out

# ---------------------------------------------------------------- 行の種類 (consclass 型)
def row_classes(Q, use_names):
    m = Q["m"]; ri, ci, va = Q["ri"], Q["ci"], Q["va"]
    isint = Q["isint"]; lb, ub = Q["lb"], Q["ub"]
    isbin = isint & (lb >= 0) & (ub <= 1)
    cnt = np.bincount(ri, minlength=m)
    nbin = np.bincount(ri, weights=isbin[ci], minlength=m)
    nint = np.bincount(ri, weights=isint[ci], minlength=m)
    one = np.bincount(ri, weights=(np.abs(va) == 1.0), minlength=m)
    integ = np.bincount(ri, weights=(va == np.round(va)), minlength=m)
    pos = np.bincount(ri, weights=(va > 0), minlength=m)
    rl, ru = Q["rl"], Q["ru"]
    eq = rl == ru
    kind = []
    for i in range(m):
        k = cnt[i]
        if k == 1: t = "singleton"
        elif nbin[i] == k and one[i] == k and (pos[i] == k or pos[i] == 0):
            b = ru[i] if np.isfinite(ru[i]) else rl[i]
            t = "setppc" if abs(abs(b) - 1) < 1e-9 else "cardinality"
        elif nbin[i] == k and integ[i] == k: t = "knapsack"
        elif k == 2 and nbin[i] >= 1: t = "varbound"
        elif nint[i] == k: t = "intlinear"
        elif nint[i] > 0: t = "mixed"
        else: t = "continuous"
        kind.append(t + ("=" if eq[i] else "<"))
    Q["_kind"] = kind
    cls = {"constype": kind}
    # 非零の数 (種類が多ければ大きい 8 つ以外を 1 つにまとめる)
    cls["nonzeros"] = [str(int(x)) for x in cnt]
    if use_names:
        cls["names"] = [re.sub(r"[0-9]+", "", nm) for nm in Q["rname"]]
    out = {}
    for key, lab in cls.items():
        vals, inv, c = np.unique(np.array(lab, dtype=object).astype(str), return_inverse=True, return_counts=True)
        if len(vals) < 2:
            continue
        if len(vals) > 9:
            order = np.argsort(-c)
            big = set(order[:8].tolist())
            inv = np.array([x if x in big else -1 for x in inv])
            vals2, inv = np.unique(inv, return_inverse=True)
            names = [("other" if x == -1 else str(vals[x])) for x in vals2]
        else:
            names = [str(x) for x in vals]
        out[key] = (names, inv)
    return out


def consclass_candidates(Q, classes, budget):
    t0 = time.time()
    res = []
    nnz = len(Q["ri"])
    for key, (names, inv) in classes.items():
        K = len(names)
        maxs = 3 if nnz > 3_000_000 else K - 1
        for s in range(1, min(maxs, K - 1) + 1):
            for S in combinations(range(K), s):
                if time.time() - t0 > budget:
                    return res, True
                LR = np.isin(inv, S)
                if LR.mean() > 0.5:
                    continue
                e = evaluate(Q, LR, np.zeros(Q["n"], bool))
                if e["nblocks"] >= 2:
                    e["how"] = f"consclass:{key}:" + "+".join(names[x] for x in S)
                    res.append((e, LR, None))
    return res, False

# ---------------------------------------------------------------- METIS
_metis = None
def metis_part(N, xadj, adj, k, ufactor, seed=1):
    global _metis
    if _metis is None:
        _metis = ctypes.CDLL(LIBMETIS)
    I = ctypes.c_int32
    opts = (I * 40)()
    _metis.METIS_SetDefaultOptions(opts)
    opts[17] = ufactor  # UFACTOR
    opts[9] = seed      # SEED
    part = np.zeros(N, np.int32)
    xa = np.ascontiguousarray(xadj, np.int32); ad = np.ascontiguousarray(adj, np.int32)
    nv, nc, np_, ob = I(N), I(1), I(k), I(0)
    P = ctypes.POINTER(I)
    rc = _metis.METIS_PartGraphKway(ctypes.byref(nv), ctypes.byref(nc), xa.ctypes.data_as(P), ad.ctypes.data_as(P),
                                    None, None, None, ctypes.byref(np_), None, None, opts, ctypes.byref(ob), part.ctypes.data_as(P))
    if rc != 1:
        raise RuntimeError(f"METIS rc {rc}")
    return part


def cover_mixed(Q, part):
    """切られた辺 (行と列の組が別の部分) を、切られた辺の多い頂点から順に貪欲に覆う (行・列の両方を使う)。"""
    m = Q["m"]; ri, ci = Q["ri"], Q["ci"]
    cut = part[ri] != part[m + ci]
    u, v = ri[cut], m + ci[cut]
    LR = np.zeros(m, bool); LC = np.zeros(Q["n"], bool)
    if len(u) == 0:
        return LR, LC
    N = m + Q["n"]
    E = np.concatenate([u, v]); F = np.concatenate([v, u])
    o = np.argsort(E, kind="stable"); E, F = E[o], F[o]
    st = np.searchsorted(E, np.arange(N + 1))
    deg = np.diff(st).astype(np.int64)
    covered = np.zeros(N, bool)
    alive = deg.copy()
    import heapq
    h = [(-int(d), int(x)) for x, d in enumerate(deg) if d > 0]
    heapq.heapify(h)
    while h:
        d, x = heapq.heappop(h)
        d = -d
        if covered[x] or alive[x] == 0:
            continue
        if d != alive[x]:
            heapq.heappush(h, (-int(alive[x]), x)); continue
        covered[x] = True
        nb = F[st[x]:st[x + 1]]
        nb = nb[~covered[nb]]
        np.subtract.at(alive, nb, 1)
        alive[x] = 0
    LR[:] = covered[:m]; LC[:] = covered[m:]
    return LR, LC


def metis_candidates(Q, ks, budget):
    t0 = time.time()
    m, n = Q["m"], Q["n"]; ri, ci = Q["ri"], Q["ci"]
    N = m + n
    u = np.concatenate([ri, m + ci]); v = np.concatenate([m + ci, ri])
    o = np.argsort(u, kind="stable")
    adj = v[o]; xadj = np.searchsorted(u[o], np.arange(N + 1))
    res = []
    for k in ks:
        for uf in (30, 300):
            if time.time() - t0 > budget:
                return res, True
            part = metis_part(N, xadj, adj, k, uf)
            rp, cp = part[:m], part[m:]
            # (1) つなぐ行だけ: 列の部分が 2 つ以上にまたがる行
            mn = np.full(m, np.iinfo(np.int32).max); mx = np.full(m, -1)
            np.minimum.at(mn, ri, cp[ci]); np.maximum.at(mx, ri, cp[ci])
            LR = mn != mx
            # (2) つなぐ列だけ
            mn2 = np.full(n, np.iinfo(np.int32).max); mx2 = np.full(n, -1)
            np.minimum.at(mn2, ci, rp[ri]); np.maximum.at(mx2, ci, rp[ri])
            LC = mn2 != mx2
            LRm, LCm = cover_mixed(Q, part)
            for tag, a, b in (("rows", LR, np.zeros(n, bool)), ("cols", np.zeros(m, bool), LC), ("mixed", LRm, LCm)):
                if a.mean() > 0.5 or b.mean() > 0.5:
                    continue
                e = evaluate(Q, a, b)
                if e["nblocks"] >= 2:
                    e["how"] = f"metis:k{k}:uf{uf}:{tag}"
                    res.append((e, a, b))
    return res, False

# ---------------------------------------------------------------- 同じ形のブロック
def _mix(x):
    x = (x + np.uint64(0x9E3779B97F4A7C15)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    x = ((x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    x = ((x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    return x ^ (x >> np.uint64(31))


def _fh(a):
    a = np.where(np.isfinite(a), np.round(np.asarray(a, float), 9), np.sign(a) * 1e300)
    return _mix(a.astype(np.float64).view(np.uint64))


def identical_blocks(Q, e):
    with np.errstate(over="ignore"):
        return _identical_blocks(Q, e)


def _identical_blocks(Q, e):
    m, n = Q["m"], Q["n"]; ri, ci, va = Q["ri"], Q["ci"], Q["va"]
    lab, LR, LC, ub_ = e["_lab"], e["_LR"], e["_LC"], e["_ub"]
    U = np.uint64
    hv = _fh(va)
    # 初めの色: 列 = 費用・境界・整数 + つなぐ行での (行の番号, 係数) の和、行 = 左右辺 + つなぐ列での (列の番号, 係数) の和
    cc = _mix(_fh(Q["cost"]) ^ _mix(_fh(Q["lb"]) + U(1)) ^ _mix(_fh(Q["ub"]) + U(2)) ^ Q["isint"].astype(U))
    rc = _mix(_fh(Q["rl"]) ^ _mix(_fh(Q["ru"]) + U(3)))
    inl = LR[ri]
    add = np.zeros(n, U); np.add.at(add, ci[inl], _mix(ri[inl].astype(U) * U(1000003) ^ hv[inl]))
    cc = _mix(cc ^ add)
    inc = LC[ci] & ~LR[ri]
    add = np.zeros(m, U); np.add.at(add, ri[inc], _mix(ci[inc].astype(U) * U(1000033) ^ hv[inc]))
    rc = _mix(rc ^ add)
    keep = ~LR[ri] & ~LC[ci]
    r, c, h = ri[keep], ci[keep], hv[keep]
    for _ in range(3):
        a = np.zeros(n, U); np.add.at(a, c, _mix(rc[r] ^ h))
        b = np.zeros(m, U); np.add.at(b, r, _mix(cc[c] ^ h ^ U(77)))
        cc = _mix(cc ^ a); rc = _mix(rc ^ b)
    rowin = ~LR; colin = np.zeros(n, bool); colin[c] = True
    nb = len(ub_)
    rb = np.searchsorted(ub_, lab[:m][rowin]); cb = np.searchsorted(ub_, lab[m:][colin])
    sig = np.zeros(nb, U)
    np.add.at(sig, rb, _mix(rc[rowin] ^ U(5))); np.add.at(sig, cb, _mix(cc[colin] ^ U(9)))
    cntr = np.bincount(rb, minlength=nb); cntc = np.bincount(cb, minlength=nb)
    sig = _mix(sig ^ _mix(cntr.astype(U)) ^ _mix(cntc.astype(U) + U(11)))
    _, grp, g = np.unique(sig, return_inverse=True, return_counts=True)
    g = np.sort(g)[::-1]
    return dict(ident_groups=int(len(g)), ident_largest=int(g[0]), ident_blocks=int(g[g >= 2].sum()),
                ident_top=[int(x) for x in g[:5]], _grp=grp)

# ---------------------------------------------------------------- 本体
def scan(p, mode, path=None, keep=False):
    """keep なら (記録, Q, 採った分解の中身 (_lab・_LR・_LC・_ub・_grp)) を返す (rowdw.py 用)。"""
    t0 = time.time()
    if path is None:
        path = PRE / f"{p}.mps.gz" if mode == "pre" else WT / ".miplib_cache" / f"{p}.mps"
    kept = None
    P = read_mps(path)
    t_read = time.time() - t0
    Q = clean(P)
    m, n, nnz = Q["m"], Q["n"], len(Q["ri"])
    rec = dict(problem=p, mode=mode, m=m, n=n, nnz=nnz, removed_fixed_cols=Q["removed_fixed_cols"], removed_rows=Q["removed_rows"],
               t_read=round(t_read, 2))
    if m == 0 or n == 0:
        rec["note"] = "empty"
        return (rec, Q, None) if keep else rec
    t1 = time.time()
    # 0. つなぐものなしの連結成分 (前処理の成分分けで解けるもの)
    e0 = evaluate(Q, np.zeros(m, bool), np.zeros(n, bool))
    rec["components"] = e0["nblocks"]
    rec["components_largest_nz"] = e0.get("nz_largest_block")
    cands = []
    if e0["nblocks"] >= 2:
        e0["how"] = "components"
        cands.append((e0, np.zeros(m, bool), np.zeros(n, bool)))
    budget = float(os.environ.get("DWSCAN_BUDGET", 120))
    cl = row_classes(Q, mode == "orig")
    cc, cut1 = consclass_candidates(Q, cl, budget)
    cands += cc
    t_cc = time.time() - t1
    ks = [2, 4, 8, 16, 32, 64]
    if nnz > 2_000_000:
        ks = [2, 8, 32]
    ks = [k for k in ks if k <= max(2, min(m, n) // 4)]
    best_cc = max((x[0]["nblocks"] for x in cc), default=0)
    if 2 < best_cc <= 256 and best_cc not in ks:
        ks.append(best_cc)
    t2 = time.time()
    mc, cut2 = metis_candidates(Q, ks, budget)
    cands += mc
    t_me = time.time() - t2
    rec.update(t_consclass=round(t_cc, 2), t_metis=round(t_me, 2), budget_hit=bool(cut1 or cut2), ncands=len(cands))
    rec["t_detect"] = round(time.time() - t1, 2)
    # 候補の一覧 (縮めた形) を残す (summ.py で基準を変えて数え直せるように)
    rec["cands"] = [[x[0]["how"], x[0]["nblocks"], round(x[0]["link_rows_frac"], 4), round(x[0]["link_cols_frac"], 4),
                     round(x[0]["white"], 4), round(x[0].get("nz_in_blocks", 0), 4), round(x[0].get("nz_largest_block", 0), 4)] for x in cands]
    # 採る分解: 非零の半分以上がブロックに入り (縁が主にならない)、最大のブロックが非零の 9 割以下のもののうち、白が最大のもの
    # (白が最大というだけだと、非零のほとんどが縁に残り小さなブロックが多いだけの分解が選ばれるため)
    cands = [x for x in cands if x[0].get("nz_in_blocks", 0) >= 0.5 and x[0].get("nz_largest_block", 1) <= 0.9]
    if cands:
        best = max(cands, key=lambda x: x[0]["white"])
        e, LR, LC = best
        LC = LC if LC is not None else np.zeros(n, bool)
        eb = evaluate(Q, LR, LC, want_blocks=True)
        t3 = time.time()
        idb = identical_blocks(Q, eb)
        # ブロックの行・つなぐ行の型の内訳 (割合の大きい順に 5 つ)。DW の下界が LP より上がるのはブロックがナップサック型などのとき
        # (集合分割・基数制約・2 変数だけのブロックは凸包が LP に近い。lit.md)
        kind = np.array(Q["_kind"])
        for nm, mask in (("blk_kinds", ~eb["_LR"]), ("link_kinds", eb["_LR"])):
            if mask.any():
                v, c = np.unique(kind[mask], return_counts=True)
                o = np.argsort(-c)[:5]
                eb[nm] = {str(v[i]): round(float(c[i]) / mask.sum(), 3) for i in o}
        if keep:
            kept = dict(eb, _grp=idb["_grp"])
        for k in list(eb):
            if k.startswith("_"):
                del eb[k]
        del idb["_grp"]
        eb["how"] = e["how"]
        rec["best"] = eb
        rec["best"].update(idb)
        rec["t_ident"] = round(time.time() - t3, 2)
        # 型ごとの最良 (つなぐ行だけ / つなぐ列あり。上の条件を満たすものの中で)
        rows_only = [x[0] for x in cands if x[0]["link_cols"] == 0]
        with_cols = [x[0] for x in cands if x[0]["link_cols"] > 0]
        if rows_only:
            b = max(rows_only, key=lambda x: x["white"])
            rec["best_rows_only"] = {k: b[k] for k in ("how", "nblocks", "link_rows_frac", "white", "nz_largest_block")}
        if with_cols:
            b = max(with_cols, key=lambda x: x["white"])
            rec["best_with_cols"] = {k: b[k] for k in ("how", "nblocks", "link_rows_frac", "link_cols_frac", "white", "nz_largest_block")}
    rec["t_detect"] = round(time.time() - t1, 2)
    return (rec, Q, kept) if keep else rec


if __name__ == "__main__":
    mode = sys.argv[1]
    probs = sys.argv[2:] or json.load(open(WT / "analysis/rel240c_20261204/problems.json"))["all"]
    out = HERE / f"scan_{mode}.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(l)["problem"] for l in open(out)}
    for p in probs:
        if p in done:
            continue
        if mode == "pre" and not (PRE / f"{p}.mps.gz").exists():
            continue
        try:
            rec = scan(p, mode)
        except Exception as ex:
            rec = dict(problem=p, mode=mode, error=repr(ex)[:300])
        with open(out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        b = rec.get("best", {})
        print(p, rec.get("m"), rec.get("n"), rec.get("t_detect"), b.get("how"), b.get("nblocks"), round(b.get("white", 0), 3),
              b.get("ident_largest"), rec.get("error", ""), flush=True)

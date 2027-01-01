"""projcut の共通: 書き出しの読み込み、等式の行空間に直交する射影、選びの式の書き直し。"""
import json, struct
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sla

class Dump:
    def __init__(s, pre):
        b = open(pre + ".bin", "rb").read(); s.j = json.load(open(pre + ".json")); s.meta = s.j["meta"]; o = [64]
        mg, n, m, s.m0, nz, k, cnz, nb = struct.unpack("<8Q", b[:64]); assert mg == 0x54414253
        def g(t, c): a = np.frombuffer(b, t, c, o[0]); o[0] += a.nbytes; return a
        s.n, s.m = n, m; s.offset, s.sense, s.obj = g("<f8", 3)
        s.lo, s.up, s.c, s.x = (g("<f8", n) for _ in range(4)); s.isint = g("u1", n).astype(bool); s.cutint = g("u1", n).astype(bool)
        s.rlo, s.rup = g("<f8", m), g("<f8", m); st = g("<u8", m + 1).astype(np.int64); ix = g("<u4", nz).astype(np.int32); v = g("<f8", nz)
        s.A = sp.csr_matrix((v, ix, st), (m, n)); s.basis = g("<u4", nb); s.src = g("u1", k); s.rhs = g("<f8", k)
        st = g("<u8", k + 1).astype(np.int64); ix = g("<u4", cnz).astype(np.int32); v = g("<f8", cnz); s.C = sp.csr_matrix((v, ix, st), (k, n)); assert o[0] == len(b)
        s.nc = s.j["ncand"]; s.eff = np.array(s.j["eff"]); s.chosen = np.array(s.j["chosen"], dtype=np.int64)
        s.glo, s.gup = s.lo.copy(), s.up.copy(); gd = s.meta.pop('gdiff', []); s.ngd = len(gd)  # 求解器の大域の境界 (LP とずれる列だけ書いてある)
        for j, l, u in gd: s.glo[int(j)], s.gup[int(j)] = (-np.inf if l <= -1e300 else l), (np.inf if u >= 1e300 else u)
        s.free = s.lo < s.up; s.eq = np.where(s.rlo[:s.m0] == s.rup[:s.m0])[0]

class Proj:
    """P v = v_F − E^T (E E^T)^+ E v_F。E E^T + δI を 1 度だけ分解し、射影を繰り返して従属な行でも真の射影へ寄せる。"""
    def __init__(s, A, eq, free):
        s.free = free; D = sp.diags(free.astype(float)); E = (A[eq] @ D).tocsr(); E.eliminate_zeros(); nr = np.sqrt(np.asarray(E.multiply(E).sum(1)).ravel())
        E = E[nr > 0]; E = sp.diags(1 / nr[nr > 0]) @ E; s.E = E.tocsr(); s.ET = s.E.T.tocsr(); s.ne = E.shape[0]
        if s.ne: s.lu = sla.splu((s.E @ s.ET + 1e-10 * sp.identity(s.ne)).tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
    def __call__(s, V, tol=1e-9, it=8):
        """V: n × k の密な行列。返り値は (PV, 残りの最大の相対値)"""
        R = V * s.free[:, None]; nv = np.maximum(np.linalg.norm(R, axis=0), 1e-300); e = 0.0
        for _ in range(it):
            if not s.ne: break
            G = s.E @ R; e = float((np.linalg.norm(G, axis=0) / nv).max())
            if e <= tol: break
            R = R - s.ET @ s.lu.solve(G)
        return R, e

def gram(d, P, blk=256):
    """候補の射影の内積の表 G = C P C^T、射影のノルム、射影した目的との余弦、残り"""
    C = d.C[:d.nc]; k = d.nc; G = np.empty((k, k)); nrm = np.empty(k); e = 0.0; cp, e0 = P(d.c[:, None]); cp = cp[:, 0]; nc = np.linalg.norm(cp)
    for a in range(0, k, blk):
        R, r = P(C[a:a + blk].toarray().T); e = max(e, r); G[:, a:a + blk] = C @ R; nrm[a:a + blk] = np.linalg.norm(R, axis=0)
    op = np.abs(C @ cp) / np.maximum(nc * nrm, 1e-300) if nc > 1e-9 * np.linalg.norm(d.c) else np.zeros(k)
    return G, nrm, np.minimum(op, 1), max(e, e0)

class Sel:
    """選びの式。cos: |余弦| の表、ratio: 効き目の倍率、op: 目的との余弦"""
    def __init__(s, d, x=None, eff=None):
        s.d = d; C = d.C[:d.nc]; s.C = C; x = d.x if x is None else x; s.x = x
        s.nn = np.sqrt(np.asarray(C.multiply(C).sum(1)).ravel()); s.viol = C @ x - d.rhs[:d.nc]; s.eff = (s.viol / s.nn) if eff is None else eff
        B = C.copy(); B.data = np.ones_like(B.data); s.len = np.diff(C.indptr); s.ints = (B @ d.isint.astype(float)) / np.maximum(s.len, 1)
        t = 1e-6; act = np.where(C.data > 0, x[C.indices] > d.glo[C.indices] + t, x[C.indices] < d.gup[C.indices] - t)
        B.data = act.astype(float); na = np.asarray(B.sum(1)).ravel(); B.data = C.data ** 2 * act; an = np.sqrt(np.asarray(B.sum(1)).ravel())
        with np.errstate(all="ignore"): s.hs = np.where((s.viol > t) & (na > 0), s.viol / (na * an), -np.inf)
    def greedy(s, order, score, cos, K, lim, good=None):
        ch = []
        for i in order:
            if len(ch) >= K: break
            l = 0.7 if good is not None and score[i] >= good else lim
            if not ch or not (cos[i, ch] > l + 1e-9).any(): ch.append(i)  # 1e-9: 余弦がちょうど上限の組の丸め
        return ch
    def hybrid(s, cos, op, ratio, K, mr, mp, anchor=None):
        q = s.eff * ratio + 0.1 * op + 0.1 * s.ints; o = np.argsort(-q, kind="stable"); b = q[o[0]] if anchor is None else min(anchor, q[o[0]])
        return s.greedy(o[q[o] >= mr * b], q, cos, K, mp, 0.9 * b), q
    def highs(s, cos, ratio, K, mp, best, fac, scale=1.0):
        q = s.hs * ratio; o = np.argsort(-q, kind="stable"); o = o[np.isfinite(q[o])]
        if not len(o): return [], q
        best = max(best * scale, q[o[0]]); keep = int((q[o] >= fac * best).sum())
        if keep <= len(o) // 20: keep = max(len(o) // 2, 1)
        return s.greedy(o[:keep], q, cos, K, mp), q
    def pick(s, cos, op, ratio, K, same=True):
        """今の式で選ぶ。same なら K 本に揃える"""
        m = s.d.meta; M = m["mode"]; an = m["mp_anchor"]; an = None if an < 0 else an
        sc = np.median(ratio) if len(ratio) else 1.0  # HiGHS の採点の「これまでの最良」は生の点数なので、倍率の中央値で移す
        if M in ("fc",): ch, q = s.hybrid(cos, op, ratio, K, 0.0, 0.9)
        elif M == "phase2": ch, q = s.highs(cos, ratio, K, 1.0001, m["best"], m["factor"], sc)
        elif M == "highs": ch, q = s.highs(cos, ratio, K, 0.5, m["best"], m["factor"], sc)
        elif M == "union":
            h, q1 = s.highs(cos, ratio, K, 0.5, m["best"], m["factor"], sc); y, q = s.hybrid(cos, op, ratio, K, 0.5, 0.3, an); ch = []; L = [list(h), list(y)]; t = 0
            while len(ch) < K and (L[0] or L[1]):
                if L[t]:
                    i = L[t].pop(0)
                    if i not in ch and not (ch and (cos[i, ch] > 0.5 + 1e-9).any()): ch.append(i)
                t ^= 1
        else: ch, q = s.hybrid(cos, op, ratio, K, 0.5, 0.3, an)
        n0 = len(ch)
        if same and n0 < K:
            lim = {"fc": 0.9, "phase2": 1.0001, "highs": 0.5, "union": 0.5}.get(M, 0.3); o = [i for i in np.argsort(-q, kind="stable") if np.isfinite(q[i])]
            S = set(ch)
            for ps in (lim, 2.0):
                for i in o:
                    if len(ch) >= K: break
                    if i not in S and not (ch and (cos[i, ch] > ps + 1e-9).any()): ch.append(i); S.add(i)
        return np.array(ch, dtype=int), n0, q

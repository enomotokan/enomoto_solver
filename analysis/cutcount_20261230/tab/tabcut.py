"""単体表のカット G・L・R・RL を、書き出した LP (src/mip/tabstr.rs) の点で作る。作りと式の説明は README。"""
import sys, time
import numpy as np, scipy.sparse as sp
from scipy.sparse.linalg import splu
INF = 1e20

def load(path):
    b = open(path, "rb").read(); o = 0
    def g(t, k):
        nonlocal o
        v = np.frombuffer(b, dtype=t, count=k, offset=o); o += v.nbytes; return v
    mag, n, m, m0, nnz, nc, cnz, nb = (int(v) for v in g("<u8", 8)); assert mag == 0x54414253
    d = dict(n=n, m=m, m0=m0); d["offset"], d["sense"], d["obj"] = g("<f8", 3)
    for k in ("lo", "up", "cost", "x"): d[k] = g("<f8", n).copy()
    d["is_int"] = g("u1", n).astype(bool); d["cut_int"] = g("u1", n).astype(bool)
    d["rlo"] = g("<f8", m).copy(); d["rup"] = g("<f8", m).copy()
    s = g("<u8", m + 1); j = g("<u4", nnz); a = g("<f8", nnz); d["A"] = sp.csr_matrix((a.copy(), j.astype(np.int32), s.astype(np.int64)), shape=(m, n))
    d["basis"] = g("<u4", nb).astype(np.int64)
    d["src"] = g("u1", nc); d["crhs"] = g("<f8", nc).copy(); s = g("<u8", nc + 1); j = g("<u4", cnz); a = g("<f8", cnz)
    d["C"] = sp.csr_matrix((a.copy(), j.astype(np.int32), s.astype(np.int64)), shape=(nc, n)); assert o == len(b)
    return d

class Tab:
    """z = (x, r)、M z = 0、M = [A, -I]。"""
    def __init__(s, d):
        n, m = d["n"], d["m"]; s.n, s.m, s.N = n, m, n + m; s.A = d["A"]; s.AT = s.A.T.tocsr(); s.absT = abs(s.AT); s.M = sp.hstack([s.A, -sp.identity(m)], format="csc")
        s.lo = np.concatenate([d["lo"], d["rlo"]]); s.up = np.concatenate([d["up"], d["rup"]]); s.lo[s.lo < -INF] = -np.inf; s.up[s.up > INF] = np.inf
        x = np.clip(d["x"], s.lo[:n], s.up[:n]); s.z = np.concatenate([x, s.A @ x]); s.xn = x
        ci = d["cut_int"]; coo = s.A.tocoo(); bad = (~ci[coo.col]) | (np.abs(coo.data - np.rint(coo.data)) > 0); ri = np.ones(m, bool); ri[coo.row[bad]] = False
        s.isint = np.concatenate([ci, ri])
        with np.errstate(invalid="ignore"):
            s.lo[s.isint] = np.ceil(s.lo[s.isint] - 1e-6); s.up[s.isint] = np.floor(s.up[s.isint] + 1e-6)
        s.fixed = s.lo >= s.up; s.basis0 = d["basis"].copy(); s.lu = splu(s.M[:, s.basis0], permc_spec="COLAMD"); s.nsolve = 0
        inb = np.zeros(s.N, bool); inb[s.basis0] = True; s.nb0 = ~inb
        dl = np.where(np.isfinite(s.lo), np.abs(s.z - s.lo), np.inf); du = np.where(np.isfinite(s.up), np.abs(s.up - s.z), np.inf)
        s.side0 = np.where(dl <= du, 1, -1); s.side0[~np.isfinite(dl) & ~np.isfinite(du)] = 0  # 1: 下限から、-1: 上限から、0: 境界なし
    def shift(s, side): return np.where(side > 0, s.lo, np.where(side < 0, s.up, 0.0))
    def ftran(s, v, et=()):
        s.nsolve += 1; y = s.lu.solve(v)
        for r, al in et: t = y[r] / al[r]; y -= al * t; y[r] = t
        return y
    def btran(s, c, et=()):
        s.nsolve += 1; c = c.copy()
        for r, al in reversed(et): c[r] = (c[r] - (al @ c - al[r] * c[r])) / al[r]
        return s.lu.solve(c, "T")
    def row(s, w): return np.concatenate([s.AT @ w, -w])
    def mir(s, w, side):
        """恒等式 (w M) z = 0 から混合整数の丸め (GMI と同値)。返り値 (列, 係数, 右辺, 効き目) か (None, 理由)。どんな w でも正しい。"""
        w = np.where(np.abs(w) < 1e-10 * max(1.0, np.abs(w).max()), 0.0, w); a = s.row(w); a[:s.n][np.abs(a[:s.n]) <= 1e-11 * (s.absT @ np.abs(w))] = 0  # 打ち消しの誤差の大きさの係数は 0 とみなす
        J = np.flatnonzero(a); a = a[J]; lo, up = s.lo[J], s.up[J]; sd = side[J]
        r = 0.0; tiny = (np.abs(a) < 1e-9) & ~s.fixed[J]
        if tiny.any():
            t = a[tiny]; v = np.where(t > 0, lo[tiny], up[tiny])
            if not np.isfinite(v).all(): return None, "無限の列の小さな係数"
            r = -float(t @ v)
        keep = ~tiny; J, a, lo, up, sd = J[keep], a[keep], lo[keep], up[keep], sd[keep]; I = s.isint[J]; fx = s.fixed[J]
        free = (sd == 0) & ~(I & (np.abs(a - np.rint(a)) < 1e-10))
        if free.any(): return None, "境界のない列"
        sh = np.where(sd > 0, lo, np.where(sd < 0, up, 0.0)); sg = np.where(sd < 0, -1.0, 1.0); b = r - float(a @ sh); f = b - np.floor(b)
        if not 0.005 <= f <= 0.995: return None, "端数"
        c = a * sg; fl = np.floor(c); F = np.where(I, fl + np.maximum(0, c - fl - f) / (1 - f), np.minimum(c, 0) / (1 - f)); F[sd == 0] = np.rint(a[sd == 0]); F[fx] = 0
        q = F * sg; rhs = float(np.floor(b) + q @ sh); full = np.zeros(s.N); full[J] = q; g = full[:s.n] + s.AT @ full[s.n:]; g[np.abs(g) <= 1e-11 * (np.abs(full[:s.n]) + s.absT @ np.abs(full[s.n:]))] = 0
        K = np.flatnonzero(g); v = g[K]
        if not len(K): return None, "空"
        sm = np.abs(v) < 1e-7 * np.abs(v).max()
        if sm.any():
            e = np.where(v[sm] > 0, s.lo[K[sm]], s.up[K[sm]])
            if not np.isfinite(e).all(): return None, "係数の幅"
            rhs -= float(v[sm] @ e); K, v = K[~sm], v[~sm]
        if np.abs(v).max() / np.abs(v).min() > 1e6: return None, "係数の幅"
        nr = np.linalg.norm(v); rhs += 1e-9 * max(abs(rhs), nr); return (K, v / nr, rhs / nr, float(v @ s.xn[K] - rhs) / nr), None

def lift_project(t, lam, maxp=20, tries=10, stop=np.inf):
    """分離 lam z_B <= floor または >= floor + 1 のまま、基底を入れ替えて正規化した深さを良くする。返り値 (途中と終わりの (w, side), 入れ替えの回数, 深さの列)"""
    et = []; B = t.basis0.copy(); nb = t.nb0 & ~t.fixed; side = t.side0.copy(); pos = np.flatnonzero(lam); w = t.btran(lam); a = t.row(w)
    val = float(lam @ t.z[B]); p0 = np.floor(val); fb = val - p0; zc = t.z.copy(); zc[t.nb0] = t.shift(side)[t.nb0]; zc[B] = t.ftran(-(t.M @ np.where(t.nb0, zc, 0)))
    f0 = float(lam @ zc[B]) - p0; out = []; ph = []
    while True:
        J = np.flatnonzero(nb & (np.abs(a) > 1e-11)); sg = np.where(side < 0, -1.0, 1.0); d = a * sg; tb = np.abs(t.z - t.shift(side)); tb[tb < 1e-9] = 0
        if (nb[J] & (side[J] == 0)).any(): break
        dj = d[J]; num = float(np.maximum(dj, 0) @ tb[J]) - f0 * (1 - fb); den = 1 + np.abs(dj).sum(); phi = num / den; ph.append(phi)
        if len(et) >= maxp or time.perf_counter() > stop: break
        v = np.zeros(t.N); v[J] = sg[J] * tb[J] * (dj > 0); P = t.ftran(t.M @ v, et) if v.any() else np.zeros(t.m); v[:] = 0; v[J] = sg[J] * np.sign(dj); Q = t.ftran(t.M @ v, et)
        best = []
        for sd in (1, -1):
            bd = t.lo[B] if sd > 0 else t.up[B]; ok = np.isfinite(bd); ok[pos] = False
            if not ok.any(): continue
            bdf = np.where(ok, bd, 0); be = zc[B] - bdf; tv = np.abs(t.z[B] - bdf); tv[tv < 1e-9] = 0
            for g in (1, -1):
                sl = ((g * P + (sd == g) * tv - g * be * (1 - fb)) * den - num * (1 + g * Q)) / den**2; sl[~ok] = np.inf
                k = np.argpartition(sl, min(tries, t.m - 1))[:tries]; best += [(sl[i], i, sd, g) for i in k if sl[i] < -1e-9]
        best.sort(); done = False
        for _, i, sd, g in best[:tries]:
            c = np.zeros(t.m); c[i] = 1; wi = t.btran(c, et); ai = t.row(wi); e = ai * sg * g; vr = B[i]; bd = t.lo[vr] if sd > 0 else t.up[vr]; be = (zc[vr] - bd) * g; tv = abs(t.z[vr] - bd) * (sd == g)
            K = np.flatnonzero(nb & (np.abs(ai) > 1e-11) & (np.arange(t.N) != vr)); K = K[side[K] != 0]; dk, ek, tk = d[K], e[K], tb[K]
            with np.errstate(divide="ignore", invalid="ignore"): br = -dk / ek
            cr = br > 1e-12
            # num・den の初めの傾き (d = 0 の列は e の符号の側) と、折れ点での変化
            pn = np.where(np.abs(dk) > 1e-11, dk > 0, ek > 0); sn = float((ek * tk)[pn].sum()) + tv - be * (1 - fb); sdn = 1 + float(np.where(pn, ek, -ek).sum())
            H = np.flatnonzero(cr); H = H[np.argsort(br[H])]
            if not len(H): continue
            gb = br[H]; dn = np.abs(ek[H]) * tk[H]; dd = 2 * np.abs(ek[H]); gap = np.diff(gb, prepend=0.0)
            # どちら向きに 0 を横切っても傾きは増える (凸)
            s1 = sn + np.concatenate([[0], np.cumsum(dn)[:-1]]); s2 = sdn + np.concatenate([[0], np.cumsum(dd)[:-1]]); nm = num + np.cumsum(s1 * gap); dm = den + np.cumsum(s2 * gap)
            fg = f0 + gb * be; ok = (fg > 0.005) & (fg < 0.995) & (np.abs(ek[H]) > 1e-6) & (dm > 0.5)
            r = np.where(ok, nm / np.maximum(dm, 0.5), np.inf); q = int(np.argmin(r))
            if not r[q] < phi - 1e-4 * abs(phi) - 1e-10: continue
            j = K[H[q]]; al = t.ftran(np.asarray(t.M[:, [j]].todense()).ravel(), et)
            if abs(al[i]) < 1e-7 or abs(al[i] - ai[j]) > 1e-5 * (1 + abs(al[i])): continue
            th = (zc[vr] - bd) / al[i]; zc[B] -= al * th; zc[j] += th; zc[vr] = bd; et.append((i, al)); B[i] = j; nb[j] = False; nb[vr] = not t.fixed[vr]; side[vr] = sd
            w = w + g * gb[q] * wi; w = t.btran(lam, et) if len(et) % 8 == 0 else w; a = t.row(w); a[j] = 0; f0 = float(lam @ zc[B]) - p0; done = True; break
        if not done: break
        out.append((w.copy(), side.copy()))
    return out, len(et), ph

def best_mir(t, w, side):
    r = [t.mir(w, side)]
    if (side != t.side0).any(): r.append(t.mir(w, t.side0))
    c = [x for x, _ in r if x]; return (max(c, key=lambda x: x[3]), None) if c else (None, r[0][1])

def generate(d, dj=None, budget=(8, 15, 8, 10), maxrows=None):
    """返り値: 腕ごとのカット、統計"""
    T0 = time.perf_counter(); t = Tab(d); st = dict(lu=time.perf_counter() - T0); cuts = {k: [] for k in "G L R RL".split()}; rej = {k: {} for k in cuts}
    def add(k, r):
        c, why = r
        if c is None: rej[k][why] = rej[k].get(why, 0) + 1; return False
        if c[3] < 1e-4: rej[k]["浅い"] = rej[k].get("浅い", 0) + 1; return False
        cuts[k].append(c); return True
    zb = t.z[t.basis0]; ib = t.isint[t.basis0]; f = zb - np.floor(zb); fr = np.where(ib, np.minimum(f, 1 - f), 0); S = np.flatnonzero(fr > 0.005); S = S[np.argsort(-fr[S], kind="stable")]
    st["frac"] = len(S); cap = maxrows or int(200 + 0.1 * min(t.m, int(t.isint[:t.n].sum()))); S = S[:cap]; e = np.zeros(t.m)
    t1 = time.perf_counter(); ng = 0; g_eff = {}
    for i in S:
        if time.perf_counter() - t1 > budget[0]: break
        e[i] = 1; w = t.btran(e); e[i] = 0; ng += 1; r = best_mir(t, w, t.side0)
        if add("G", r): g_eff[int(i)] = r[0][3]
    st["G"] = dict(rows=ng, sec=time.perf_counter() - t1)
    def lp_arm(key, lams, bud):
        t1 = time.perf_counter(); k0 = t.nsolve; piv = []; nr = 0; gain = []; up = 0
        for lam, e0 in lams:
            if time.perf_counter() - t1 > bud: break
            nr += 1; o, np_, ph = lift_project(t, lam, stop=t1 + bud * 1.2); piv.append(np_)
            if not o: continue
            c = [best_mir(t, w, s) for w, s in o]; add(key, c[-1]); good = [x for x in c if x[0]]
            if good:
                b = max(good, key=lambda x: x[0][3])
                if b is not c[-1] and b[0][3] > 1.01 * (c[-1][0][3] if c[-1][0] else 0): add(key, b)
                if e0: gain.append(b[0][3] / e0)
            if ph[0] < 0: up += ph[-1] < 1.01 * ph[0]
        st[key] = dict(rows=nr, of=len(lams), piv=int(sum(piv)), moved=int(sum(p > 0 for p in piv)), deeper=int(up), solves=t.nsolve - k0, sec=time.perf_counter() - t1, effratio=float(np.median(gain)) if gain else None)
    def unit(i): v = np.zeros(t.m); v[i] = 1; return v
    lp_arm("L", [(unit(i), g_eff.get(int(i))) for i in S], budget[1])
    # reduce-and-split
    t1 = time.perf_counter(); cn = np.flatnonzero(t.nb0 & ~t.fixed & ~t.isint); lamR = []; shr = []; nh = 0
    if len(cn) and len(S):
        rest = np.flatnonzero(ib & (fr <= 0.005) & ~t.fixed[t.basis0]); hcap = int(max(20, min(400, 3e7 / t.N))); H = np.concatenate([S, rest])[:hcap]; Sx = {int(i): k for k, i in enumerate(H[:len(S)])}
        rows = []; hs = []
        for i in H:
            if time.perf_counter() - t1 > budget[2] * 0.4: break
            a = t.row(t.btran(unit(i)))[cn]; a[np.abs(a) < 1e-10] = 0; rows.append(sp.csr_matrix(a)); hs.append(i)
        if not rows: rows, hs = [sp.csr_matrix((1, len(cn)))], [H[0]]
        H = np.array(hs); nh = len(H); Cc = sp.vstack(rows).tocsr(); wts = [np.ones(len(cn))]
        if dj is not None:
            r = np.abs(dj[cn]); q = np.quantile(r, 1 / 3); wts.append((r <= max(q, 1e-9)).astype(float))
        seen = set()
        for wt in wts:
            D = Cc @ sp.diags(wt); G = np.asarray((D @ D.T).todense()); dg = G.diagonal().copy()
            for k, i in enumerate(H):
                if int(i) not in Sx or dg[k] < 1e-14 or time.perf_counter() - t1 > budget[2]: continue
                cs = np.where(dg > 1e-14, G[k]**2 / np.maximum(dg, 1e-300) / dg[k], 0); cs[k] = 0
                for T_ in (8, 40):
                    T = np.argsort(-cs, kind="stable")[:T_]; T = T[cs[T] > 1e-6]; lam = np.zeros(nh); lam[k] = 1
                    if len(T):
                        g = G[np.ix_(T, T)]; lam[T] = np.rint(np.clip(np.linalg.lstsq(g + 1e-9 * dg[T].max() * np.eye(len(T)), -G[T, k], rcond=None)[0], -1000, 1000))
                        if lam @ G @ lam >= dg[k]: lam[:] = 0; lam[k] = 1
                    for _ in range(30):  # 1 本ずつの引き算で下がる間
                        gr = G @ lam; m_ = np.where(dg > 1e-14, np.rint(-gr / np.maximum(dg, 1e-300)), 0); m_[k] = 0; de = 2 * m_ * gr + m_**2 * dg; j = int(np.argmin(de))
                        if de[j] > -1e-3 * dg[k] or abs(lam[j] + m_[j]) > 1000: break
                        lam[j] += m_[j]
                    nw = float(lam @ G @ lam); key = tuple(np.flatnonzero(lam)) + tuple(lam[lam != 0])
                    if nw > 0.98 * dg[k] or key in seen: continue
                    seen.add(key); full = np.zeros(t.m); full[H] = lam; r = best_mir(t, t.btran(full), t.side0); shr.append((max(nw, 0) / dg[k]) ** .5)
                    if add("R", r): lamR.append((full, r[0][3]))
    st["R"] = dict(rows=nh, short=len(shr), shrink=float(np.median(shr)) if shr else None, sec=time.perf_counter() - t1)
    lamR.sort(key=lambda x: -x[1]); lp_arm("RL", lamR[:cap], budget[3])
    for k in cuts:
        c = cuts[k]; st[k].update(n=len(c), nnz=float(np.mean([len(x[0]) for x in c])) if c else 0, dyn=float(np.median([np.abs(x[1]).max() / np.abs(x[1]).min() for x in c])) if c else None, eff=float(np.median([x[3] for x in c])) if c else None, rej=rej[k])
    return cuts, st, t

"""構造の検出 (README 1 節の A)。python3 detect.py <pre.mps> で割合を JSON 1 行。関数は bound.py も使う。
行の集まりを 1 つの構造として返す: rows (残す行)、block (列 → 塊の番号、-1 は外)。"""
import json, sys, time
from collections import defaultdict
import numpy as np, scipy.sparse as sp, highspy
from numba import njit
INF = 1e20

class P: pass
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); l = h.getLp(); p = P()
    p.n, p.m = l.num_col_, l.num_row_; p.c = np.array(l.col_cost_); p.lo = np.array(l.col_lower_); p.up = np.array(l.col_upper_)
    p.rl = np.array(l.row_lower_); p.ru = np.array(l.row_upper_); a = l.a_matrix_; p.off = l.offset_
    A = sp.csc_matrix((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(p.m, p.n)); A.eliminate_zeros(); p.A = A.tocsr(); p.A.sort_indices(); p.C = p.A.tocsc()
    p.int = np.array([t != highspy.HighsVarType.kContinuous for t in l.integrality_]) if len(l.integrality_) else np.zeros(p.n, bool)
    p.bin = p.int & (p.lo >= 0) & (p.up <= 1); p.max = l.sense_ == highspy.ObjSense.kMaximize
    if p.max: p.c = -p.c
    p.len = np.diff(p.A.indptr); p.nnz = p.A.nnz
    R = np.repeat(np.arange(p.m), p.len); J = p.A.indices; V = p.A.data; p.R = R
    lens = np.maximum(p.len, 1)
    def cnt(mask): return np.bincount(R, mask, p.m)
    p.allbin = cnt(p.bin[J]) == p.len; p.allint = cnt(p.int[J]) == p.len
    av = np.abs(V); mx = np.zeros(p.m); np.maximum.at(mx, R, av); mn = np.full(p.m, np.inf); np.minimum.at(mn, R, av); p.unit = (mx - mn) <= 1e-9 * mx; p.mx = mx
    neg = cnt(V < 0); p.nneg = neg
    # 補変数にしたときの「1 つだけ・高々 1 つ・1 つ以上・個数」の右辺
    u = np.where(p.ru < INF, p.ru, np.inf) / np.maximum(mx, 1e-300) + neg; w = np.where(p.rl > -INF, p.rl, -np.inf) / np.maximum(mx, 1e-300) + neg
    p.hi, p.lw = u, w; eq = p.rl == p.ru; p.eq = eq; s = p.allbin & p.unit
    k = np.full(p.m, 7)                                   # 7 その他 (0-1・整数だけ、係数ふぞろい = ナップサック)
    k[~p.allint] = 6                                      # 連続を含む
    k[(cnt(~p.int[J]) == p.len)] = 5                      # 連続だけ
    k[s] = 4                                              # 個数
    k[s & ~eq & (w > -np.inf) & (np.round(w) == 1)] = 3    # 被覆
    k[s & ~eq & (u < np.inf) & (np.round(u) == 1)] = 2     # 詰め
    k[s & eq & (np.round(u) == 1)] = 1                    # 分割
    k[(p.len == 2)] = 0                                   # 2 本の行 (結びつき)
    p.cls = k; return p

@njit(cache=True)
def _net(order, ip, ix, v, integ, m, n):
    par = np.arange(m); pr = np.zeros(m, np.int8); cnt = np.zeros(n, np.int64); fr = np.full(n, -1); fs = np.zeros(n); sc = np.zeros(n); rs = np.zeros(m); ok = np.zeros(m, np.bool_)
    for i in order:
        a, b = ip[i], ip[i + 1]
        if a == b: continue
        r = 0.0; good = True
        for k in range(a, b):
            j = ix[k]
            if cnt[j] >= 2: good = False; break
            if integ[j]: q = 1.0 / abs(v[k])
            elif sc[j] > 0: q = 1.0 / (abs(v[k]) * sc[j])
            else: continue
            if r == 0: r = q
            elif abs(r - q) > 1e-9 * r: good = False; break
        if not good: continue
        if r == 0: r = 1.0 / abs(v[a])
        roots = []; pars = []
        for k in range(a, b):
            j = ix[k]
            if cnt[j] == 1:
                t = fr[j]; x = t; q = 0
                while par[x] != x: q ^= pr[x]; x = par[x]
                # 圧縮
                y = t; qq = q
                while par[y] != y:
                    nx = par[y]; o = pr[y]; par[y] = x; pr[y] = qq; qq ^= o; y = nx
                need = q ^ (1 if (v[k] > 0) == (fs[j] > 0) else 0)  # 同じ符号なら向きを逆に
                roots.append(x); pars.append(need)
        if len(roots) > 1:
            o = np.argsort(np.array(roots)); 
            for t in range(1, len(o)):
                if roots[o[t]] == roots[o[t - 1]] and pars[o[t]] != pars[o[t - 1]]: good = False; break
        if not good: continue
        ok[i] = True; rs[i] = r
        for t in range(len(roots)):
            x = roots[t]
            if par[x] == x and x != i: par[x] = i; pr[x] = pars[t]
        for k in range(a, b):
            j = ix[k]
            if cnt[j] == 0: fr[j] = i; fs[j] = v[k]
            if sc[j] == 0: sc[j] = 1.0 if integ[j] else 1.0 / (abs(v[k]) * r)
            cnt[j] += 1
    flip = np.zeros(m, np.int8)
    for i in range(m):
        x = i; q = 0
        while par[x] != x: q ^= pr[x]; x = par[x]
        flip[i] = q
    return ok, flip, rs, sc, cnt

def net(p):
    best = None; L = p.len; A = p.A
    for o in (np.lexsort((-L, ~p.eq)), np.argsort(-L, kind="stable"), np.argsort(L, kind="stable"), np.arange(p.m)):
        r = _net(o.astype(np.int64), A.indptr.astype(np.int64), A.indices.astype(np.int64), A.data, p.int, p.m, p.n)
        # 2 本の列が乗る非零を重く見る (1 本ずつの列だけなら「1 つだけ」の集まりで、網の働きはない)
        s = (L[r[0]].sum() + (r[4] == 2).sum())
        if best is None or s > best[0]: best = (s, r)
    ok, flip, rs, sc, cnt = best[1]; two = cnt == 2
    B = p.A[ok]; oneh = ok & ((p.cls == 1) | (p.cls == 2)); a1 = np.asarray((p.A[oneh] != 0).sum(0)).ravel()
    st = dict(rows=np.flatnonzero(ok), block=np.where(cnt > 0, 0, -1), flip=flip, rs=rs, sc=sc, cnt=cnt)
    st["info"] = dict(two=int(two.sum()), assign=int((two & (a1 == 2)).sum()), flow=int((two & (a1 < 2)).sum()), one=int((cnt == 1).sum()), twoint=int((two & p.int).sum()))
    return st

@njit(cache=True)
def _disj(order, ip, ix, n):
    used = np.full(n, -1); pick = []
    for i in order:
        g = True
        for k in range(ip[i], ip[i + 1]):
            if used[ix[k]] >= 0: g = False; break
        if g:
            for k in range(ip[i], ip[i + 1]): used[ix[k]] = len(pick)
            pick.append(i)
    return used, pick

def inside(p, block):
    """列が全部 1 つの塊に入る行"""
    b = block[p.A.indices]; f = np.full(p.m, 1 << 40); np.minimum.at(f, p.R, b); g = np.full(p.m, -2); np.maximum.at(g, p.R, b)
    return (f == g) & (f >= 0)
def knap(p):
    cand = np.flatnonzero((p.cls == 7) & (p.len >= 3))
    if not len(cand): return None
    o = cand[np.argsort(-p.len[cand], kind="stable")]
    used, pick = _disj(o.astype(np.int64), p.A.indptr.astype(np.int64), p.A.indices.astype(np.int64), p.n)
    return dict(rows=np.sort(np.array(pick)), block=used, info=dict(blocks=len(pick), maxlen=int(p.len[np.array(pick)].max())))
def gubknap(p, k):
    if k is None: return None
    r = np.flatnonzero(inside(p, k["block"]))
    if len(r) <= len(k["rows"]): return None
    return dict(rows=r, block=k["block"], info=dict(blocks=k["info"]["blocks"], extra=int(len(r) - len(k["rows"]))))
def fac(p):
    """y = 0 なら行のほかの列が全部 0 になる行 (Σ a x ≤ C y、a > 0、x ≥ 0)"""
    V, J, R = p.A.data, p.A.indices, p.R; own = defaultdict(list)
    for sgn, b in ((1, p.ru), (-1, -p.rl)):
        z = np.abs(b) < 1e-9; v = V * sgn; ng = np.bincount(R, v < 0, p.m); bad = np.bincount(R, (v > 0) & (np.abs(p.lo[J]) > 0), p.m)
        good = z & (ng == 1) & (bad == 0) & (p.len >= 2)
        k = np.flatnonzero(good[R] & (v < 0) & p.bin[J])
        for t in k: own[int(J[t])].append(int(R[t]))
    if not own: return None
    ip, ix = p.A.indptr, p.A.indices; sz = {y: sum(ip[i + 1] - ip[i] - 1 for i in r) for y, r in own.items()}
    used = np.full(p.n, -1); nb = 0; dis = np.zeros(p.n, bool)
    for y in sorted(own, key=lambda y: -sz[y]):
        if used[y] >= 0: continue
        rr = [i for i in own[y] if (used[ix[ip[i]:ip[i + 1]]] < 0).all()]
        if not rr: continue
        for i in rr: used[ix[ip[i]:ip[i + 1]]] = nb
        nb += 1
    r = np.flatnonzero(inside(p, used)); bs = np.bincount(used[used >= 0])
    cap = np.isin(r, np.flatnonzero(p.len > 2)).sum()
    return dict(rows=r, block=used, info=dict(blocks=nb, maxcols=int(bs.max()), caprows=int(cap)))
def comp(p, hard=False):
    """hard: 残りの行が結びつき・分割・詰め・連続だけの塊 (LP でほぼ整数) を外し、下界が上がりうる塊だけから選ぶ"""
    typ = p.cls * 2 + p.eq; ts = [t for t in np.unique(typ)]; best = None
    combos = [(t,) for t in ts] + [(a, b) for i, a in enumerate(ts) for b in ts[i + 1:]]
    for co in combos:
        keep = ~np.isin(typ, co) & (p.len >= 2)
        if not keep.any() or hard and all(t // 2 in (0, 1, 2, 5) for t in np.unique(typ[keep])): continue
        B = p.A[keep]; G = sp.bmat([[None, B != 0], [(B != 0).T, None]], format="csr"); nc, lab = sp.csgraph.connected_components(G, directed=False); lab = lab[B.shape[0]:]
        deg = np.asarray((B != 0).sum(0)).ravel() > 0; bs = np.bincount(lab[deg], minlength=nc)
        if (bs > 0).sum() < 2 or bs.max() > min(3000, 0.5 * p.n): continue
        s = p.len[keep].sum()
        if best is None or s > best[0]: best = (s, keep, np.where(deg, lab, -1), co, bs)
    if best is None: return None
    s, keep, lab, co, bs = best; u = np.unique(lab[lab >= 0]); mp = np.full(lab.max() + 2, -1); mp[u] = np.arange(len(u)); lab = np.where(lab >= 0, mp[lab], -1)
    typs = set((typ[keep]).tolist())
    return dict(rows=np.flatnonzero(inside(p, lab)), block=lab, info=dict(blocks=len(u), maxcols=int(bs.max()), out=[int(x) for x in co], easy=bool(all(t // 2 in (0, 1, 2, 5) for t in typs))))
def label(p, rows):
    B = p.A[rows]; G = sp.bmat([[None, B != 0], [(B != 0).T, None]], format="csr"); nc, lab = sp.csgraph.connected_components(G, directed=False)
    lab = lab[B.shape[0]:]; deg = np.asarray((B != 0).sum(0)).ravel() > 0; u = np.unique(lab[deg]); mp = np.full(nc, -1); mp[u] = np.arange(len(u)); return np.where(deg, mp[lab], -1), len(u)
def cut(p):
    """z = xy・z = |x − y|・三角。3 本組が 2 本以上の行に出るか、x + y − z ≤ 1 と z ≤ x がそろう組"""
    t3 = np.flatnonzero((p.len == 3) & p.allbin & p.unit); ip, ix, V = p.A.indptr, p.A.indices, p.A.data; g = defaultdict(list)
    for i in t3: g[tuple(ix[ip[i]:ip[i + 1]].tolist())].append(int(i))
    rows = [i for r in g.values() if len(r) >= 2 for i in r]; multi = len(rows)
    vb = set(); vr = {}
    for i in np.flatnonzero((p.len == 2) & p.allbin & p.unit & (p.nneg == 1)):
        a, b = ip[i], ip[i] + 1
        up = V[a] > 0 if p.ru[i] < INF else V[a] < 0
        if abs((p.ru[i] if p.ru[i] < INF else p.rl[i])) > 1e-9: continue
        z, x = (ix[a], ix[b]) if up else (ix[b], ix[a]); vr[(int(z), int(x))] = int(i)
    pr = 0; S = set(rows)
    for k, r in g.items():
        for i in r:
            v = V[ip[i]:ip[i + 1]]
            s = 1 if (v > 0).sum() == 2 else -1
            if (s * v < 0).sum() != 1: continue
            b = p.ru[i] if s > 0 else -p.rl[i]
            if abs(b / p.mx[i] - 1) > 1e-9: continue
            z = k[int(np.argmax(s * v < 0))]; o = [x for x in k if x != z]; h = [vr[(z, x)] for x in o if (z, x) in vr]
            if h: pr += 1; S.add(i); S.update(h)
    if not S: return None
    rows = np.array(sorted(S)); lab, nb = label(p, rows)
    return dict(rows=rows, block=lab, info=dict(blocks=nb, triple=multi, prod=pr, maxcols=int(np.bincount(lab[lab >= 0]).max())))
def order(p):
    """大 M の先後 (u − v + M x ≤ b)、両向きの対、3 本組の推移 (1 ≤ y + y' + y'' ≤ 2 の形)"""
    ip, ix, V = p.A.indptr, p.A.indices, p.A.data; g = defaultdict(int); R = []
    for i in np.flatnonzero((p.len == 3) & ~p.allbin):
        j = ix[ip[i]:ip[i + 1]]; v = V[ip[i]:ip[i + 1]]; b = p.bin[j]
        if b.sum() != 1 or p.eq[i]: continue
        o = np.flatnonzero(~b)
        if abs(v[o[0]] + v[o[1]]) > 1e-9: continue
        s = 1 if p.ru[i] < INF else -1; pos = j[o[0]] if s * v[o[0]] > 0 else j[o[1]]; ng = j[o[1]] if pos == j[o[0]] else j[o[0]]
        g[(int(pos), int(ng))] += 1; R.append(i)
    both = sum(1 for (a, b) in g if a < b and (b, a) in g)
    lop = np.flatnonzero((p.len == 3) & p.allbin & p.unit & (np.abs(p.hi - 2) < 1e-9))
    if len(lop):  # 推移の行: どの列も多くの 3 本組に出る
        c = np.bincount(ix[np.isin(p.R, lop)], minlength=p.n); good = c[ix[ip[lop]]] >= 2; lop = lop[good]
    rows = np.unique(np.concatenate([np.array(R, int), lop.astype(int)]))
    if not len(rows): return None
    lab, nb = label(p, rows)
    return dict(rows=rows, block=lab, info=dict(blocks=nb, bigm=len(R), both=both, trans=int(len(lop)), maxcols=int(np.bincount(lab[lab >= 0]).max())))
def tree(p, nt):
    """網の流れの弧に x ≤ u y があり、y が「1 つだけ」の行に入り、その行の弧の行き先が 1 点にそろう所"""
    two = nt["cnt"] == 2; ip, ix, V = p.A.indptr, p.A.indices, p.A.data; arc = {}
    for i in np.flatnonzero((p.len == 2) & (np.abs(np.where(p.ru < INF, p.ru, 0)) < 1e-9) & ~p.eq):
        a, b = ix[ip[i]:ip[i + 1]]
        if p.bin[a] and two[b] and not p.bin[b]: arc[int(a)] = int(b)
        elif p.bin[b] and two[a] and not p.bin[a]: arc[int(b)] = int(a)
    if not arc: return None
    inn = np.zeros(p.m, bool); inn[nt["rows"]] = True; C = p.C; hit = 0; cols = 0
    for i in np.flatnonzero(p.cls == 1):
        ys = [int(y) for y in ix[ip[i]:ip[i + 1]]]; xs = [arc[y] for y in ys if y in arc]
        if len(xs) < max(2, 0.5 * len(ys)): continue
        hd = None
        for x in xs:
            e = {(int(r), np.sign(v) * (1 - 2 * nt["flip"][r])) for r, v in zip(C.indices[C.indptr[x]:C.indptr[x + 1]], C.data[C.indptr[x]:C.indptr[x + 1]]) if inn[r]}
            hd = e if hd is None else hd & e
        if hd: hit += 1; cols += len(xs)
    return dict(hit=hit, cols=cols) if hit else None
def share(p, s):
    r = s["rows"]; c = s["block"] >= 0
    return dict(rows=round(len(r) / p.m, 4), cols=round(float(c.mean()), 4), nnz=round(float(p.len[r].sum() / p.nnz), 4), intcols=round(float(c[p.int].mean()), 4) if p.int.any() else 0, **s["info"])
def all_(p):
    n = net(p); k = knap(p); d = dict(net=n, knap=k, gubknap=gubknap(p, k), fac=fac(p), comp=comp(p), comp2=comp(p, True), cut=cut(p), order=order(p))
    if d["comp"] and d["comp2"] and np.array_equal(d["comp"]["rows"], d["comp2"]["rows"]): d["comp2"] = None
    return {a: b for a, b in d.items() if b is not None}, tree(p, n)
if __name__ == "__main__":
    t = time.time(); p = load(sys.argv[1]); d, tr = all_(p)
    print(json.dumps(dict(problem=sys.argv[1].split("/")[-1][:-4], n=p.n, m=p.m, nnz=p.nnz, nint=int(p.int.sum()), sec=round(time.time() - t, 1), tree=tr, **{k: share(p, v) for k, v in d.items()})))

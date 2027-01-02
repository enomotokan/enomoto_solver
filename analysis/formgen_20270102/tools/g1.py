"""G1: 選びの組 S (ちょうど 1 つ・高々 1 つ) と、S の列を含む行の塊 R についての、分け方ごとの写しの射影。
 組 S の枝 k (高々 1 つなら「どれも偽」の枝も) ごとに P_k = {y : R の行に z = e_k を入れたもの, 境界}。整数解はどれかの P_k に入るので、**どんな向き π でも**
   π y ≥ Σ_k m_k z_k,  m_k = min{π y : y ∈ P_k}   (高々 1 つなら π y ≥ m_0 + Σ_k (m_k − m_0) z_k)
 が成り立つ。π は「LP 解 (y*, z*) を写しの和に書けるか」の LP (書けない量の最小化) の双対から取る。写しは z*_k > 0 の枝だけ作り、残りの枝は m_k の LP だけ解く (持ち上げ)。
 塊の中の 0-1 列が分数なら、その列の 0・1 でも枝を分ける (枝の重さは LP の変数)。"""
import sys, time, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "presgap_20270102/tools"))
from lib import *
import onemerge


def quiet(**o):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    for k, v in o.items(): h.setOptionValue(k, v)
    return h


class G1:
    def __init__(s, m, tl=15, swap=True):
        t = time.time(); new = []; s.B = m['I'] & (m['lb'] == 0) & (m['ub'] == 1); C = onemerge.cliques(m, tl, new)
        if swap: new += onemerge.swap(m, C, tl=tl) or []
        new = sorted({tuple(sorted(c)) for c in new if len(c) > 1})
        if new:                                                     # 行としても使う (元の行の足し合わせなので正しい)
            m = dict(m); I = [i for i, c in enumerate(new) for _ in c]; J = [f >> 1 for c in new for f in c]; V = [-1. if f & 1 else 1. for c in new for f in c]
            m['A'] = sp.vstack([m['A'].tocsr(), sp.csr_matrix((V, (I, J)), shape=(len(new), m['A'].shape[1]))]).tocsc(); m['rl'] = np.r_[m['rl'], np.full(len(new), -INF)]; m['ru'] = np.r_[m['ru'], [1. - sum(f & 1 for f in c) for c in new]]
        s.m = m; s.A = m['A'].tocsr(); s.A.sort_indices(); s.C = m['A'].tocsc(); s.C.sort_indices(); s.n = s.A.shape[1]; s.nnew = len(new)
        cl, eq = C[0], C[1]; best = {}
        for c, e in zip(cl, eq): best[c] = best.get(c, False) or e
        s.S = [(sorted(c), e) for c, e in best.items()]; s.mem = collections.defaultdict(list)
        for g, (c, _) in enumerate(s.S):
            for f in c: s.mem[f >> 1].append(g)
        s.free = m['lb'] < m['ub']; s.nsel = len(s.S); s.tdet = time.time() - t; s.eff = {}; s.pm = {}; s.cm = {}; s.nfix = np.asarray((s.A != 0) @ (~(m['lb'] < m['ub'])).astype(float)).astype(int); s.ext = False; s.stat = collections.Counter()

    def rows(s, g, x, cap):
        """組 g の塊: LP 解で正の文字の列を含む行 (どの枝でも右辺が同じ行は LP 解がもう満たす) を、S の外の列でつないだ成分。
        大きすぎる成分は、共有する列ごとの星に分ける。0-1 でない列を共有する短い行も 1 段だけ足す"""
        A, C = s.A, s.C; S = {f >> 1 for f in s.S[g][0]}; free = s.free; R = {int(i) for f in s.S[g][0] if (1 - x[f >> 1] if f & 1 else x[f >> 1]) > 1e-7 for i in C.indices[C.indptr[f >> 1]:C.indptr[(f >> 1) + 1]] if A.indptr[i + 1] - A.indptr[i] <= cap + len(S)}
        cap = max(cap, 4 * len(R)); ys = lambda i: [j for j in A.indices[A.indptr[i]:A.indptr[i + 1]].tolist() if free[j] and j not in S]; Y = {}; st = collections.defaultdict(list)
        for i in sorted(R):
            y = ys(i)
            if y:
                Y[i] = y
                for j in y: st[j].append(i)
        for j in list(st):
            if not s.B[j] and C.indptr[j + 1] - C.indptr[j] <= cap:
                for i in C.indices[C.indptr[j]:C.indptr[j + 1]].tolist():
                    if i not in Y and A.indptr[i + 1] - A.indptr[i] <= 3:
                        y = ys(i); Y[i] = y
                        for q in y: st[q].append(i)
        seen = set(); out = set()
        for i0 in list(Y):
            if i0 in seen: continue
            q = [i0]; seen.add(i0); c = []; nz = 0; cs = set()
            while q:
                i = q.pop(); c.append(i); nz += len(Y[i])
                for j in Y[i]:
                    if j not in cs:
                        cs.add(j)
                        for r in st[j]:
                            if r not in seen: seen.add(r); q.append(r)
            if nz <= cap: out.add(tuple(sorted(c)))
            for j in cs:                                              # 0-1 でない列の星は、S と星の列だけの行 (和の一致など) も入れる
                if not s.B[j] and len(st[j]) > 1:
                    r = s.close(g, tuple(sorted({q for i in st[j] for q in Y[i]})))
                    for i in r: Y.setdefault(i, ys(i))
                    if sum(len(Y[i]) for i in r) <= cap: out.add(r)
            out |= {tuple(sorted(st[j])) for j in cs if len(st[j]) > 1 and sum(len(Y[i]) for i in st[j]) <= cap} | {(i,) for i in c if len(Y[i]) <= cap}
        return sorted(out, key=lambda c: (sum(len(Y[i]) for i in c), c))

    def cuts(s, x, deadline, cap=400):
        """LP 解 x が破る行: (係数の辞書, 右辺, 破れ ÷ ノルム)"""
        nmax = max(50, len(x) // 5); lit = lambda f: 1 - x[f >> 1] if f & 1 else x[f >> 1]; out = []; fr = np.where(s.B & (x > 1e-6) & (x < 1 - 1e-6))[0]; todo = {}
        for j in fr:
            for g in s.mem.get(int(j), ()):
                if g not in todo:
                    c, e = s.S[g]; v = np.array([max(0., lit(f)) for f in c]); r = 0. if e else max(0., 1 - v.sum()); todo[g] = float(1 - (v ** 2).sum() - r * r)
        # 試す順: (組の種類, 塊の大きさ) ごとに「当たり + 1」÷「使った手間 + 平均の手間」の大きいものから。塊を作る手間と試す手間は半々にする。同じ種類の中は分数の大きい組から
        kind = collections.defaultdict(list); que = {}; won = collections.defaultdict(list); tg = ts = 0.; tb = tl = time.time()
        for g in sorted(todo, key=lambda g: (todo[g], -g)):
            if todo[g] > 1e-6: kind[(s.S[g][1], len(s.S[g][0]).bit_length())].append(g)
        def rate(k):
            e = s.eff.get(k); return (e[0] + 1) / (e[1] + wb) if e else 1 / wb
        while kind or que:
            now = time.time()
            if now > deadline or len(out) >= nmax: s.stat['cut_short'] += 1; return out
            if out and now - tl > tl - tb: s.stat['dry'] += 1; return out      # 当たりのない時間が、この回の最後の当たりまでの時間を越えた: 先に LP を解き直す
            wb = (sum(w for _, w in s.eff.values()) + 1e-3) / max(1, len(s.eff)); t0 = time.time()
            if kind and (not que or tg <= ts):
                best = lambda k: max((rate(q) for q in s.eff if q[0] == k), default=1 / wb); k = max(kind, key=lambda k: (best(k), k)); g = kind[k].pop()
                if not kind[k]: del kind[k]
                for R in s.rows(g, x, cap): que.setdefault((k, len(R).bit_length()), collections.deque()).append((g, R))
                tg += time.time() - t0; continue
            k = max(que, key=lambda k: (rate(k), k[0], -k[1])); g, R = que[k].popleft()
            if not que[k]: del que[k]
            if any(q <= set(R) for q in won[g]): continue
            r = s.sep(g, R, x); s.stat['try'] += 1; e = s.eff.setdefault(k, [0, 0.])
            if r: out.append(r); won[g].append(set(R)); s.stat['hit'] += 1; e[0] += 1; tl = time.time()
            d = time.time() - t0; e[1] += d; ts += d
        return out

    def prep(s, g, R):
        """塊の中身: Y、行 (Y の列の番号, 係数)、枝の組 [(右辺の下限, 上限, 文字の一覧)] (None = どれも偽)。右辺が同じ枝は P_k が同じなので 1 つにまとめる"""
        key = (g, tuple(R))
        if key in s.pm: return s.pm[key]
        m, A = s.m, s.A; c, exact = s.S[g]; pos = {f >> 1: f & 1 for f in c}; idx = {}; loc = []; rl, ru = [], []; D = collections.defaultdict(dict)
        for q, i in enumerate(R):
            a = []; base = 0.
            for j, v in zip(A.indices[A.indptr[i]:A.indptr[i + 1]], A.data[A.indptr[i]:A.indptr[i + 1]]):
                j = int(j); v = float(v)
                if j in pos:
                    D[j][q] = -v if pos[j] else v
                    if pos[j]: base += v                         # 1 − x の文字: 既定 (偽) で x = 1
                elif m['lb'][j] == m['ub'][j]: base += v * m['lb'][j]
                else: a.append((idx.setdefault(j, len(idx)), v))
            loc.append(a); rl.append(m['rl'][i] - base); ru.append(m['ru'][i] - base)
        Y = list(idx); q = len(R); rl, ru = np.array(rl), np.array(ru); cls = {}
        for f in list(c) + ([] if exact else [None]):
            d = np.zeros(q)
            if f is not None:
                for i, v in D.get(f >> 1, {}).items(): d[i] = v
            l, u = rl - d, ru - d; cls.setdefault(l.tobytes() + u.tobytes(), (l, u, []))[2].append(f)
        lo, up = m['lb'][Y], m['ub'][Y]; it = m['I'][Y]; M = np.zeros((q, len(Y))); c2 = {}
        for i, r in enumerate(loc):
            for u, a in r: M[i, u] += a
        Mp, Mn = np.maximum(M, 0), np.minimum(M, 0); big = 1e20; nzp, nzn = (Mp > 0).astype(float), (Mn < 0).astype(float)
        for l, u, L in cls.values():
            lk, uk, l, u, emp = s.prop(M, Mp, Mn, nzp, nzn, lo, up, it, l, u)
            if emp: l = np.full(q, INF); u = np.full(q, -INF); lk, uk = lo, up      # この枝は空 (文字は 0)
            c2.setdefault(l.tobytes() + u.tobytes() + lk.tobytes() + uk.tobytes(), (l, u, [], lk, uk, emp))[2].extend(L)
        s.pm[key] = r = (Y, loc, list(c2.values())); return r

    def prop(s, M, Mp, Mn, nzp, nzn, lo, up, it, l, u):
        """l ≤ M y ≤ u と境界を、整数の列は丸めながら止まるまで伝える。箱だけで成り立つ側は落とす"""
        lo = lo.copy(); up = up.copy(); q, p = M.shape
        for _ in range(20):
            fl, fu = np.isfinite(lo) & (lo > -1e20), np.isfinite(up) & (up < 1e20); L0, U0 = np.where(fl, lo, 0), np.where(fu, up, 0)
            mn = Mp @ L0 + Mn @ U0; im = nzp @ ~fl + nzn @ ~fu; mx = Mp @ U0 + Mn @ L0; ix = nzp @ ~fu + nzn @ ~fl; ch = False
            e = 1e-7 * np.maximum(1, np.abs(np.where(np.abs(u) < 1e20, u, 0))); e2 = 1e-7 * np.maximum(1, np.abs(np.where(np.abs(l) < 1e20, l, 0)))
            if ((u < 1e20) & (im == 0) & (mn > u + e)).any() or ((l > -1e20) & (ix == 0) & (mx < l - e2)).any(): return lo, up, l, u, True
            for i in np.flatnonzero((u < 1e20) & (im <= 1) | (l > -1e20) & (ix <= 1)):
                for j in np.flatnonzero(M[i]):
                    a = M[i, j]
                    if u[i] < 1e20:                                   # a y ≤ u − (ほかの最小)
                        own = fl[j] if a > 0 else fu[j]
                        if im[i] - (not own) == 0:
                            v = (u[i] - (mn[i] - (a * (L0[j] if a > 0 else U0[j]) if own else 0))) / a
                            if a > 0:
                                v = np.floor(v + 1e-6) if it[j] else v
                                if v < up[j] - 1e-6 * max(1, abs(v)): up[j] = v if it[j] else v + 1e-9 * max(1, abs(v)); ch = True
                            else:
                                v = np.ceil(v - 1e-6) if it[j] else v
                                if v > lo[j] + 1e-6 * max(1, abs(v)): lo[j] = v if it[j] else v - 1e-9 * max(1, abs(v)); ch = True
                    if l[i] > -1e20:                                  # a y ≥ l − (ほかの最大)
                        own = fu[j] if a > 0 else fl[j]
                        if ix[i] - (not own) == 0:
                            v = (l[i] - (mx[i] - (a * (U0[j] if a > 0 else L0[j]) if own else 0))) / a
                            if a > 0:
                                v = np.ceil(v - 1e-6) if it[j] else v
                                if v > lo[j] + 1e-6 * max(1, abs(v)): lo[j] = v if it[j] else v - 1e-9 * max(1, abs(v)); ch = True
                            else:
                                v = np.floor(v + 1e-6) if it[j] else v
                                if v < up[j] - 1e-6 * max(1, abs(v)): up[j] = v if it[j] else v + 1e-9 * max(1, abs(v)); ch = True
            if (lo > up + 1e-6).any(): return lo, up, l, u, True
            up = np.maximum(lo, up)
            if not ch: break
        return lo, up, np.where((ix == 0) & False | (im == 0) & (l <= mn + e2), -INF, l), np.where((ix == 0) & (u >= mx - e), INF, u), False

    def close(s, g, Y):
        """S と Y (と固定された列) だけの行の全部。LP 解で 0 の枝の行もここで入る (入れないと、重みがその枝へ逃げる)"""
        key = (g, Y)
        if key not in s.cm:
            A, C = s.A, s.C; S = {f >> 1 for f in s.S[g][0]}; ok = S | set(Y); cnt = collections.Counter()
            for j in ok: cnt.update(C.indices[C.indptr[j]:C.indptr[j + 1]].tolist())
            s.cm[key] = tuple(sorted(i for i, k in cnt.items() if k + s.nfix[i] == A.indptr[i + 1] - A.indptr[i] and any(j in ok and j not in S for j in A.indices[A.indptr[i]:A.indptr[i + 1]].tolist())))
        return s.cm[key]

    def sep(s, g, R, x):
        m = s.m; Y, loc, cls = s.prep(g, R); p, q = len(Y), len(R)
        if not p or len(cls) < 2: return None
        lo, up = m['lb'][Y], m['ub'][Y]; yx = np.clip(x[Y], lo, up); val = lambda f: max(0., 1 - x[f >> 1] if f & 1 else x[f >> 1]); tot = sum(val(f) for f in s.S[g][0]); w = []
        for k, (_, _, L, _, _, _) in enumerate(cls):
            v = sum(max(0., 1 - tot) if f is None else val(f) for f in L)
            if v > 1e-7: w.append((k, v))
        for k, v in w:
            if cls[k][5] and v > 1e-6:                              # 空の枝: 文字は 0 (「どれも偽」が空なら、和 ≥ 1)
                r = collections.defaultdict(float); b = 0.
                for f in (s.S[g][0] if None in cls[k][2] else cls[k][2]):
                    sg = 1. if None in cls[k][2] else -1.
                    if f is None: continue
                    if f & 1: r[f >> 1] -= sg; b -= sg
                    else: r[f >> 1] += sg
                if None in cls[k][2]:
                    for f in cls[k][2]:                               # 同じ組に入った文字も 0
                        if f is not None:
                            if f & 1: r[f >> 1] += 1.; b += 1.
                            else: r[f >> 1] -= 1.
                    b += 1.
                r = {j: a for j, a in r.items() if a}; nr = sum(a * a for a in r.values()) ** .5; viol = b - sum(a * x[j] for j, a in r.items())
                if nr and viol > 1e-5 * nr: s.stat['fix'] += 1; return r, b, viol / nr
        if len(w) < 2: return None
        t = sum(v for _, v in w); w = [(k, v / t) for k, v in w]; branch = lambda k: (cls[k][0], cls[k][1], cls[k][3], cls[k][4])
        if all((cls[k][0] < -1e20).all() and (cls[k][1] > 1e20).all() for k, _ in w):      # 正の枝の行がどれも箱で成り立つ: LP なしで箱の和だけ見る
            bl = sum(v * np.where(cls[k][3] > -1e20, cls[k][3], -INF) for k, v in w); bu = sum(v * np.where(cls[k][4] < 1e20, cls[k][4], INF) for k, v in w); dv = np.maximum(bl - yx, yx - bu) / np.maximum(1, np.abs(yx)); u = int(dv.argmax())
            if dv[u] < 1e-6: return None
            pi = np.zeros(p); pi[u] = 1. if bl[u] > yx[u] else -1.; r = s.lift(pi, loc, cls, p, q, lo, up, Y, x, None); return ((g, tuple(R), None) if s.ext and p > 1 else r) if r else None
        fb = [u for u in range(p) if s.B[Y[u]] and 1e-6 < yx[u] < 1 - 1e-6]; fb.sort(key=lambda u: -min(yx[u], 1 - yx[u]))
        for split in [None] + fb[:1]:
            sz = sum(p + sum(len(a) for a, d, e in zip(loc, *branch(k)[:2]) if abs(d) < 1e20 or abs(e) < 1e20) for k, _ in w) * (1 if split is None else 2)
            if sz > 100000: s.stat['big'] += 1; return None
            r = s.member(w, loc, branch, p, q, lo, up, yx, split)
            if r is None: continue
            pi, use = r
            # 証明に要る行の列へ縮める。枝の中の伝播で締めた境界を使っていると、縮めた塊では緩んで効かないので、そのときは元の塊の閉包で持ち上げる
            nz = {Y[u] for u in np.flatnonzero(pi)}; d = dict(zip(Y, pi))
            for Y2 in (sorted(nz | {Y[u] for i, a in zip(loc, use) if a for u, _ in i}), sorted(Y)):
                R2 = s.close(g, tuple(Y2)); k = None if split is None or Y[split] not in Y2 else Y[split]; Y3, l3, c3 = s.prep(g, list(R2))
                if not nz <= set(Y3): continue
                r = s.lift(np.array([d.get(j, 0.) for j in Y3]), l3, c3, len(Y3), len(R2), m['lb'][Y3], m['ub'][Y3], Y3, x, None if k is None else Y3.index(k))
                if r: return (g, R2, k) if s.ext and len(Y2) > 1 else r
        return None

    def block(s, t):
        """写しの形: 足す列 [(下限, 上限)] と行 [({列: 係数}, {足す列: 係数}, 下限, 上限)]。列 = 枝の組ごとの Y の写し (split があれば 0・1 の枝の重さも)"""
        g, R, sp_ = t; m = s.m; Y, loc, cls = s.prep(g, list(R)); p = len(Y); sp_ = sp_ if sp_ in Y else None; cols = []; rows = []; sm = [dict() for _ in Y]
        for l, u, L, clo, cup, emp in cls:
            lam = collections.Counter(); k0 = 0.                  # λ = k0 + Σ lam x
            for f in L:
                for h, a in ([(h, -1) for h in s.S[g][0]] if f is None else [(f, 1)]):
                    if h & 1: k0 += a; lam[h >> 1] -= a
                    else: lam[h >> 1] += a
                if f is None: k0 += 1
            if emp: rows.append((dict(lam), {}, -k0, -k0)); continue
            br = [(dict(lam), {}, k0)]
            if sp_ is not None:
                a, b = len(cols), len(cols) + 1; cols += [(0., 1. if clo[Y.index(sp_)] - 1e-6 <= h <= cup[Y.index(sp_)] + 1e-6 else 0.) for h in (0, 1)]; rows.append(({j: -v for j, v in lam.items()}, {a: 1., b: 1.}, k0, k0)); br = [({}, {a: 1.}, 0.), ({}, {b: 1.}, 0.)]
            for h, (X, E, c0) in enumerate(br):
                o = len(cols)
                for u_, j in enumerate(Y):
                    a, b = float(clo[u_]), float(cup[u_])
                    if j == sp_: a = b = float(h)
                    cols.append((0. if a == 0 else -INF, 0. if b == 0 else INF)); sm[u_][o + u_] = 1.
                    if a != 0 and a > -1e20: rows.append(({i: -a * v for i, v in X.items()}, {o + u_: 1., **{i: -a * v for i, v in E.items()}}, a * c0, INF))
                    if b != 0 and b < 1e20: rows.append(({i: -b * v for i, v in X.items()}, {o + u_: 1., **{i: -b * v for i, v in E.items()}}, -INF, b * c0))
                for a, dl, du in zip(loc, l, u):
                    W = {o + u_: v for u_, v in a}
                    for d, sd in ((dl, 1), (du, -1)):
                        if abs(d) < 1e20: rows.append(({i: -d * v for i, v in X.items()}, {**W, **{i: -d * v for i, v in E.items()}}, d * c0 if sd > 0 else -INF, INF if sd > 0 else d * c0))
        for j, a in zip(Y, sm): rows.append(({j: -1.}, a, 0., 0.))
        return cols, rows

    def member(s, w, loc, branch, p, q, lo, up, yx, split):
        """min Σ |y* − Σ_k w^k|、w^k ∈ λ_k P_k。双対が π。use = 双対が 0 でない行 (破れの証明に要る行) の印"""
        br = [(f, v, b) for f, v in w for b in ((None,) if split is None else (0, 1))]; nb = len(br); N = nb * p + nb + 2 * p; I = []; J = []; V = []; L = []; U = []; r = 0
        for u in range(p):
            for b in range(nb): I.append(r); J.append(b * p + u); V.append(1.)
            I += [r, r]; J += [nb * p + nb + u, nb * p + nb + p + u]; V += [1., -1.]; L.append(yx[u]); U.append(yx[u]); r += 1
        for a, (f, v) in enumerate(w):
            k = 1 if split is None else 2
            for h in range(k): I.append(r); J.append(nb * p + a * k + h); V.append(1.)
            L.append(v); U.append(v); r += 1
        own = {}; cl = np.full(N, -INF); cu = np.full(N, INF); cl[nb * p:] = 0.
        for b, (f, v, h) in enumerate(br):
            dl, du, lo, up = branch(f); la = nb * p + b
            for i in range(q):
                for side, d in ((1, dl[i]), (-1, du[i])):
                    if abs(d) > 1e20: continue
                    for u, a in loc[i]: I.append(r); J.append(b * p + u); V.append(a)
                    own[r] = i; I.append(r); J.append(la); V.append(-d); L.append(0. if side > 0 else -INF); U.append(INF if side > 0 else 0.); r += 1
            for u in range(p):
                l_, u_ = lo[u], up[u]
                if u == split:
                    if not lo[u] - 1e-6 <= h <= up[u] + 1e-6: cu[la] = 0.
                    l_ = u_ = float(h)
                if l_ == 0: cl[b * p + u] = 0.
                elif l_ > -1e20: I += [r, r]; J += [b * p + u, la]; V += [1., -l_]; L.append(0.); U.append(INF); r += 1
                if u_ == 0: cu[b * p + u] = 0.
                elif u_ < 1e20: I += [r, r]; J += [b * p + u, la]; V += [1., -u_]; L.append(-INF); U.append(0.); r += 1
        sc = np.maximum(1., np.abs(yx)); M = sp.csc_matrix((V, (I, J)), shape=(r, N)); c = np.zeros(N); c[nb * p + nb:] = np.r_[1 / sc, 1 / sc]; h = quiet()
        h.passModel(toh(dict(A=M, c=c, lb=cl, ub=cu, rl=np.array(L), ru=np.array(U), I=np.zeros(N, bool)))); h.run(); s.stat['lp'] += 1
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal or h.getInfo().objective_function_value < 1e-6: return None
        du = np.array(h.getSolution().row_dual); use = np.zeros(q, bool)
        for a, i in own.items(): use[i] |= abs(du[a]) > 1e-9
        pi = -du[:p]; pi[np.abs(pi) < 1e-9 * np.abs(pi).max()] = 0.; return pi / np.abs(pi).max(), use

    def lift(s, pi, loc, cls, p, q, lo, up, Y, x, split):
        """枝の組ごとの m = min π y"""
        h = quiet(); M = sp.csc_matrix(([a for r in loc for _, a in r], ([i for i, r in enumerate(loc) for _ in r], [u for r in loc for u, _ in r])), shape=(q, p))
        h.passModel(toh(dict(A=M, c=pi, lb=lo, ub=up, rl=np.zeros(q), ru=np.zeros(q), I=np.zeros(p, bool)))); ix = np.arange(q, dtype=np.int32); iy = np.arange(p, dtype=np.int32); mm = []
        for l, u, _, clo, cup, emp in cls:
            b = INF
            if emp: mm.append(INF); continue
            h.changeColsBounds(p, iy, clo, cup)
            for v in ((None,) if split is None else (0., 1.)):
                if v is not None:
                    if not clo[split] - 1e-6 <= v <= cup[split] + 1e-6: continue
                    h.changeColBounds(split, v, v)
                h.changeRowsBounds(q, ix, np.maximum(l, -INF), np.minimum(u, INF)); h.run(); s.stat['lp'] += 1; t = h.getModelStatus()
                if t == highspy.HighsModelStatus.kInfeasible: continue
                b = min(b, h.getInfo().objective_function_value if t == highspy.HighsModelStatus.kOptimal else -INF)
            if b == -INF: s.stat['unb'] += 1; return None
            mm.append(b)
        fin = [v for v in mm if v < INF]
        if not fin: return None
        s.stat['emp'] += len(mm) - len(fin); mm = [v if v < INF else max(fin) for v in mm]
        nn = [v for v, (_, _, L) in zip(mm, (c[:3] for c in cls)) if None in L]; m0 = nn[0] if nn else max(zip((len(L) for _, _, L in (c[:3] for c in cls)), mm))[1]
        r = collections.defaultdict(float); b = m0
        for u, v in enumerate(pi):
            if v: r[Y[u]] += float(v)
        for v, (_, _, L) in zip(mm, (c[:3] for c in cls)):
            d = v - m0
            for f in L:
                if f is None or d == 0: continue
                if f & 1: b += d; r[f >> 1] += d
                else: r[f >> 1] -= d
        b -= 1e-7 * max(1., abs(b)); viol = b - sum(a * x[j] for j, a in r.items()); nr = sum(a * a for a in r.values()) ** .5
        return (dict(r), b, viol / nr) if nr > 0 and viol > 1e-5 * nr else None

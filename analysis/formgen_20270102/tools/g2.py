"""G2: 行の足し合わせ → 境界の差し替え → 丸め (MIR。除数 δ を最大の係数より大きく取ると Σ min(w, b) x ≥ b の切り詰めそのもの)。
 今の集計つき c-MIR との違いは 3 つ: (1) 可変上限の行は右辺の整数の列が何本でもよく、左辺の流れも何本でもよい  Σ_f a_f f ≤ C + Σ_k u_k x_k。足した行の中の同じ容量の行の流れは t = max v_f / a_f でまとめて 1 回だけ差し替える。
 (2) 今使っている容量の行だけで押さえられる行は、差し替えの手間が増えないので、まとめて足す (品種をまたぐ切り口)。(3) 足す本数に上限を置かず、一番良かった本数の 2 倍まで伸びなければ止める。
 正しさ: 行の非負の和 (等式は符号自由)・列の境界・可変上限の行・整数の列の MIR だけを使う。"""
import time, math, collections, itertools
import numpy as np
INF = float("inf")


class G2:
    def __init__(s, m, hull=True):
        s.m = m; A = s.A = m['A'].tocsr(); A.sort_indices(); s.C = m['A'].tocsc(); s.C.sort_indices(); s.lb, s.ub = m['lb'], m['ub']; s.I = m['I']; n = A.shape[1]; s.hull = hull; s.bin = s.I & (s.lb >= 0) & (s.ub <= 1)
        s.stat = collections.Counter(); s.cap = []; s.of = collections.defaultdict(list); s.row = [(A.indices[a:b].tolist(), A.data[a:b].tolist()) for a, b in zip(A.indptr[:-1], A.indptr[1:])]; rl, ru = m['rl'], m['ru']
        for i, (J, V) in enumerate(s.row):
            for g, r in ((1, ru[i]), (-1, -rl[i])):
                if abs(r) > 1e15 or len(J) < 2: continue
                F = {}; Q = {}; c = float(r); ok = True                 # Σ F ≤ c + Σ Q
                for j, v in zip(J, V):
                    v *= g
                    if s.lb[j] == s.ub[j]: c -= v * s.lb[j]
                    elif v > 0:
                        if not s.lb[j] > -1e15: ok = False; break
                        if s.bin[j]: c -= v * s.lb[j]                    # 0-1 の列は下限で捨てる
                        else: F[j] = v; c -= v * s.lb[j]                 # 流れは下限からの分 f − l
                    elif s.I[j] and s.lb[j] > -1e15: Q[j] = -v; c -= v * s.lb[j]
                    else:
                        if not s.ub[j] < 1e15: ok = False; break
                        c -= v * s.ub[j]
                if ok and F and Q and c >= -1e-9 * max(1, abs(r)):
                    k = len(s.cap); s.cap.append((F, Q, max(c, 0.), i))
                    for f in F: s.of[f].append(k)
        s.gub = collections.defaultdict(set)
        for i, (J, V) in enumerate(s.row):
            if len(J) > 1 and len(J) < 60 and all(s.I[j] and s.lb[j] == 0 and s.ub[j] == 1 for j in J) and (all(v == V[0] for v in V)) and (V[0] > 0 and ru[i] == V[0] or V[0] < 0 and rl[i] == V[0]):
                for j in J: s.gub[j].add(i)

    def side(s, i, g):
        """g × 行 ≥ の形の右辺 (なければ None)"""
        r = s.m['rl'][i] if g > 0 else -s.m['ru'][i]; return float(r) if abs(r) < 1e15 else None

    def subst(s, v, b, x, force=False):
        """Σ v x ≥ b の差し替え: (整数の項 {(列, 補か): 係数}, 残す連続の項 {(列, 補か) か ('v', 容量の番号): 係数}, 右辺, 使った容量の行, 列ごとの損)"""
        G = collections.defaultdict(float); K = {}; loss = {}; by = collections.defaultdict(list); lb, ub = s.lb, s.ub; used = {}; pot = {}
        for j, a in v.items():
            if abs(a) < 1e-11: continue
            l, u = lb[j], ub[j]
            if l == u: b -= a * l; continue
            if s.I[j] and not (a > 0 and j in s.of):
                if not s.bin[j]: loss[j] = abs(a) * (x[j] - l if a > 0 else u - x[j]) if (l if a > 0 else -u) > -1e15 else 0.
                if a < 0 and u < 1e15 or a > 0 and not l > -1e15:
                    if not u < 1e15: return None
                    G[j, 1] -= a; b -= a * u
                elif l > -1e15: G[j, 0] += a; b -= a * l
                else: return None
                continue
            if a < 0:
                best = (x[j] - l if l > -1e15 else INF, None)
                for k in s.of.get(j, ()):
                    F, Q, c, _ = s.cap[k]
                    if len(F) == 1:
                        sl = (c + sum(q * (x[i] - lb[i]) for i, q in Q.items())) / F[j] - (x[j] - l)
                        if sl < best[0] - 1e-9: best = (sl, k)
                if best[0] == INF: return None
                b -= a * l
                if best[1] is not None:                                  # f = (c + Σ q x)/F − t、t ≥ 0 は残す
                    F, Q, c, _ = s.cap[best[1]]; b -= a * c / F[j]
                    for i, q in Q.items(): G[i, 0] += a * q / F[j]
                    K['v', best[1], j] = -a; loss[j] = -a * best[0]
                else: loss[j] = -a * best[0]
                continue
            r = s.pick(j, a, x)
            if r is not None: by[r].append(j)
            elif s.I[j]:
                if not l > -1e15: return None
                G[j, 0] += a; b -= a * l; loss[j] = a * (x[j] - l)
            elif l > -1e15 and (x[j] - l <= u - x[j]): K[j, 0] = a; b -= a * l; loss[j] = a * (x[j] - l)
            elif u < 1e15: b -= a * u; loss[j] = a * (u - x[j])
            else: return None
        for k, J in by.items():
            F, Q, c, _ = s.cap[k]; t = max(v[j] / F[j] for j in J); up = t * (c + sum(q * (x[i] - lb[i]) for i, q in Q.items())); now = sum(v[j] * (x[j] - lb[j]) for j in J); b -= sum(v[j] * lb[j] for j in J)
            pot[k] = t
            if up - now <= now + 1e-9:
                used[k] = t; b -= t * c
                for i, q in Q.items(): G[i, 0] += t * q
                for j in J: loss[j] = (up - now) / len(J)
            else:
                for j in J:
                    if s.I[j]: G[j, 0] += v[j]
                    else: K[j, 0] = v[j]
                    loss[j] = v[j] * (x[j] - lb[j])
        return G, K, b, used, loss, pot

    def pick(s, j, a, x):
        """流れ j を押さえる容量の行: 流れの多いもの、同じなら余裕の小さいもの"""
        c = s.of.get(j)
        if not c: return None
        return c[0] if len(c) == 1 else min(c, key=lambda k: (-len(s.cap[k][0]), s.cap[k][2] + sum(q * (x[i] - s.lb[i]) for i, q in s.cap[k][1].items()), k))

    def val(s, t, x): return s.ub[t[0]] - x[t[0]] if t[1] else x[t[0]] - s.lb[t[0]]

    def mir(s, r, x):
        """一番破れる MIR: (効き目, δ, 切り上げた右辺, 係数, f0)"""
        G, K, b = r[:3]
        if b <= 1e-7 or not G: return None
        key = [t for t, g in G.items() if abs(g) > 1e-11]
        if not key: return None
        g = np.array([G[t] for t in key]); z = np.maximum(0, np.array([s.val(t, x) for t in key])); rg = np.array([s.ub[t[0]] - s.lb[t[0]] for t in key]); kv = 0.; kn = 0.
        for t, a in K.items():
            if t[0] == 'v': F, Q, c, _ = s.cap[t[1]]; kv += a * max(0., (c + sum(q * (x[i] - s.lb[i]) for i, q in Q.items())) / F[t[2]] - (x[t[2]] - s.lb[t[2]]))
            else: kv += a * s.val(t, x)
            kn += a * a
        fr = (z > 1e-6) & (z < rg - 1e-6); D = sorted({round(abs(a), 10) for a in g[fr]} | {max(abs(g).max(), b) * 1.01})
        if len(D) > 24: D = [D[int(i)] for i in np.linspace(0, len(D) - 1, 24)]
        best = None
        for rd in range(2):
            d = np.array(D)[:, None]; bb = b / d[:, 0]; f0 = bb - np.floor(bb + 1e-9); f0 = np.where(f0 < 0, 0, f0); ok = (f0 > 1e-3) & (f0 < 1 - 1e-9) | (bb < 1); f0 = np.where(ok, np.maximum(f0, 1e-9), 1.); q = g[None, :] / d; fl = np.floor(q + 1e-9); H = fl + np.minimum(np.maximum(q - fl, 0), f0[:, None]) / f0[:, None]
            rhs = np.floor(bb + 1e-9) + 1; lhs = H @ z + kv / (d[:, 0] * f0); nr = np.sqrt((H ** 2).sum(1) + kn / (d[:, 0] * f0) ** 2); e = np.where(ok, (rhs - lhs) / nr, -INF); i = int(e.argmax())
            if best is None or e[i] > best[0]: best = (float(e[i]), D[i], float(rhs[i]), H[i].copy(), float(f0[i]))
            D = [best[1] / 2, best[1] / 4, best[1] / 8]
        return (*best, key)

    def back(s, r, t, x):
        """元の列に戻した行 (係数, 右辺, 効き目)"""
        e, d, rhs, H, f0, key = t; c = collections.defaultdict(float)
        for (j, cp), h in zip(key, H):
            if cp: c[j] -= h; rhs -= h * s.ub[j]
            else: c[j] += h; rhs += h * s.lb[j]
        for q, a in r[1].items():
            a /= d * f0
            if q[0] == 'v':
                F, Q, cc, _ = s.cap[q[1]]; rhs -= a * cc / F[q[2]]; rhs -= a * s.lb[q[2]]; c[q[2]] -= a
                for i, w in Q.items(): c[i] += a * w / F[q[2]]; rhs += a * w / F[q[2]] * s.lb[i]
            else: c[q[0]] += a; rhs += a * s.lb[q[0]]
        c = {j: a for j, a in c.items() if abs(a) > 1e-11}; rhs -= 1e-8 * max(1, abs(rhs)); nr = sum(a * a for a in c.values()) ** .5
        return (c, rhs, (rhs - sum(a * x[j] for j, a in c.items())) / nr) if nr else None

    def closure(s, v, b, used, inr, x):
        """今の容量の行だけで押さえられる行を、t を増やさない倍率でまとめて足す"""
        cand = set()
        for k in used:
            for f in s.cap[k][0]: cand.update(s.C.indices[s.C.indptr[f]:s.C.indptr[f + 1]].tolist())
        bad = {s.cap[k][3] for k in used}; n = 0
        for i in sorted(cand):
            if i in inr or i in bad: continue
            for g in (1, -1):
                r = s.side(i, g)
                if r is None: continue
                J, V = s.row[i]; d = r; sc = INF; ok = True
                for j, a in zip(J, V):
                    a *= g
                    if s.lb[j] == s.ub[j]: d -= a * s.lb[j]
                    elif j in v or s.bin[j]: ok = False; break             # ほかの項と混ざるものは普通の足し込みに任せる
                    elif a < 0:
                        if not s.lb[j] > -1e15: ok = False; break
                        d -= a * s.lb[j]
                    else:
                        k = s.pick(j, a, x)
                        if k not in used: ok = False; break
                        sc = min(sc, used[k] * s.cap[k][0][j] / a); d -= a * s.lb[j]
                if not ok or d <= 1e-9 or sc == INF: continue
                for j, a in zip(J, V): v[j] = v.get(j, 0.) + sc * g * a
                b += sc * r; inr[i] = sc * g; n += 1; break
        s.stat['closure'] += n; return b, n

    def cuts(s, x, deadline):
        m = s.m; ax = s.A @ x; cands = []; du = getattr(s, 'du', None)
        for i in range(len(s.row)):
            J, V = s.row[i]
            if len(J) > 2000: continue
            for g in (1, -1):
                r = s.side(i, g)
                if r is None: continue
                sl = g * ax[i] - r; nr = sum(a * a for a in V) ** .5 or 1.
                if sl / nr > 1e-4 or not any(s.I[j] or j in s.of for j in J): continue
                cands.append((-sum(min(abs(x[j] - round(x[j])), 1) * abs(a) if s.I[j] else 0. if j not in s.of else .1 * abs(a) for j, a in zip(J, V)) / nr, i, g))
        out = []; cands.sort(); s.stat['start'] += len(cands)
        for _, i, g in cands:
            if time.time() > deadline: s.stat['cut_short'] += 1; break
            for cl in (False, True):
                c = s.path(i, g, x, cl)
                if c: out += c
        return out

    def path(s, i, g, x, cl):
        J, V = s.row[i]; v = {j: g * a for j, a in zip(J, V)}; b = s.side(i, g); inr = {i: g}; best = None; nb = 1; step = 1; out = []
        while True:
            for rep in range(2):
                r = s.subst(v, b, x)
                if r is None or not cl or not r[5] or rep: break
                b, k = s.closure(v, b, r[5], inr, x)
                if not k: break
            if r is None: break
            if cl and len(inr) == step == 1: return out                  # 足せる行がなければ、もう一方の道と同じ
            t = s.mir(r, x); s.stat['mir'] += 1
            if t and t[0] > 1e-4:
                c = s.back(r, t, x)
                if c and c[2] > 1e-4 and (best is None or c[2] > best[2] * 1.001): best = c; nb = step; bw = r
            if step > 2 * nb + 3: break
            # 損の大きい連続の列を、逆の符号で持つ行で消す
            mv = None
            for j, _ in sorted(((j, l) for j, l in r[4].items() if l > 1e-7), key=lambda t: (-t[1], t[0]))[:6]:
                for q in s.C.indices[s.C.indptr[j]:s.C.indptr[j + 1]].tolist():
                    if q in inr or len(s.row[q][0]) > 500: continue
                    Jq, Vq = s.row[q]; a = Vq[Jq.index(j)]; la = -v[j] / a; gs = 1 if la > 0 else -1; rs = s.side(q, gs)
                    if rs is None: continue
                    sl = (gs * sum(a_ * x[j_] for j_, a_ in zip(Jq, Vq)) - rs) * abs(la)
                    sc = (sl, len(Jq), q)
                    if mv is None or sc < mv[0]: mv = (sc, q, la, rs, gs)
                if mv: break
            if mv is None: break
            _, q, la, rs, gs = mv
            for j, a in zip(*s.row[q]):
                v[j] = v.get(j, 0.) + la * a
                if abs(v[j]) < 1e-9 * max(1., abs(la * a)): del v[j]
            b += abs(la) * rs; inr[q] = la; step += 1
        if best:
            out.append(best); s.stat['hit'] += 1; s.stat[f'len{min(nb, 9)}'] += 1
            if s.hull:
                h = s.ghull(bw, x)
                if h and h[2] > best[2]: out.append(h); s.stat['hull'] += 1
        return out

    def ghull(s, r, x):
        """Σ w x ≥ b (0-1、w > 0) を、高々 1 つの組ごとの段で見た点の凸包 (単調な面) で切る。組が 6 つ以下・点が 2 万以下のときだけ"""
        from scipy.optimize import linprog
        G, K, b = r[:3]
        if K or any(c or g < 0 or s.ub[j] > 1 or s.lb[j] for (j, c), g in G.items() if abs(g) > 1e-11): return None
        w = {j: g for (j, _), g in G.items() if g > 1e-11}; L = []; todo = set(w)
        while todo:
            j = min(todo); q = max((({i for i in todo if h in s.gub[i]}) for h in s.gub[j]), key=len, default={j}); L.append(sorted(q, key=lambda k: (w[k], k))); todo -= q
        tot = 1
        for q in L: tot *= len(q) + 1
        if len(L) > 6 or tot > 20000: return None
        N = sorted(w); at = {j: i for i, j in enumerate(N)}; P = []
        for c in itertools.product(*[range(len(q) + 1) for q in L]):
            u = [w[q[i - 1]] if i else 0. for q, i in zip(L, c)]; t = sum(u)
            if t >= b * (1 - 1e-9) and all(i == 0 or t - a + (w[q[i - 2]] if i > 1 else 0) < b * (1 - 1e-9) for q, i, a in zip(L, c, u)): v = np.zeros(len(N)); v[[at[q[i - 1]] for q, i in zip(L, c) if i]] = 1; P.append(v)
        if not P: return None
        Mo = []
        for q in L:
            for a, c in zip(q, q[1:]): g = np.zeros(len(N)); g[at[a]] = 1; g[at[c]] = -1; Mo.append(g)
        rr = linprog([x[j] for j in N], A_ub=np.vstack([-np.array(P)] + ([np.array(Mo)] if Mo else [])), b_ub=np.r_[-np.ones(len(P)), np.zeros(len(Mo))], bounds=(0, 1), method='highs')
        if rr.status: return None
        c = {j: float(a) for j, a in zip(N, rr.x) if a > 1e-9}; nr = sum(a * a for a in c.values()) ** .5; return (c, 1 - 1e-7, (1 - rr.fun) / nr) if nr and rr.fun < 1 - 1e-5 else None

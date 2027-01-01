"""クリークの取り出し (A の追加)。文字は j (x_j) か n+j (1 - x_j)。
出どころ: 行 = 0-1 だけ・係数が同じ・裏返しなしの行の組そのもの / 裏返し = 係数は同じで裏返しの文字を含む行 / 係数違い = 係数の違う行 (連続列などは動ける側に寄せて外す) / カット = 根のカットの行 / 合わせ = 節の LP で、2 文字の衝突を複数の行から集めて広げたもの。
"""
import numpy as np
def extract(M, rlo, rup, lo, up, isbin, m0, n, cap=400000):
    C, src, seen = [], [], set(); tot = 0
    def put(L, s):
        nonlocal tot
        L = np.unique(L); k = L.tobytes()
        if len(L) < 2 or k in seen or tot > 20 * cap: return
        seen.add(k); C.append(L); src.append(s); tot += len(L)
    for i in range(M.shape[0]):
        J, a = M.indices[M.indptr[i]:M.indptr[i + 1]], M.data[M.indptr[i]:M.indptr[i + 1]]
        for sg, rhs in ((1, rup[i]), (-1, -rlo[i])):
            if not abs(rhs) < 1e20: continue
            w = sg * a; mn = np.minimum(w * lo[J], w * up[J]); b = isbin[J] & (up[J] > lo[J])
            if b.sum() < 2 or not np.isfinite(mn).all(): continue
            sl = rhs - mn.sum(); W = np.abs(w[b]); L = np.where(w[b] > 0, J[b], n + J[b]); e = 1e-6 * max(1, abs(rhs)) 
            if sl < 0: continue
            o = np.argsort(-W, kind="stable"); W, L = W[o], L[o]
            if W[0] + W[1] <= sl + e: continue
            k = 1 + int((W[:-1] + W[1:] > sl + e).sum()); eq = np.ptp(W[:k]) <= 1e-9 * W[0] and k == len(W) and b.sum() == len(J)
            s = "カット" if i >= m0 else "行" if eq and (L < n).all() else "裏返し" if np.ptp(W[:k]) <= 1e-9 * W[0] else "係数違い"
            put(L[:k], s)
            for t in range(k, min(len(W), k + 50)): # 前の部分のうち、この小さい文字と両立しないもの + この文字
                q = int((W[:k] + W[t] > sl + e).sum())
                if q < 1: break
                put(np.append(L[:q], L[t]), "カット" if i >= m0 else "係数違い")
    return C, src
class Table:
    def __init__(s, C, src, n):
        import scipy.sparse as sp
        s.C, s.src, s.n = C, src, n; s.M = sp.csr_matrix((np.ones(sum(map(len, C))), np.concatenate(C), np.cumsum([0] + [len(c) for c in C])), shape=(len(C), 2 * n)) if C else None
        s.T = s.M.tocsc() if C else None; s.nb = {}
    def nbr(s, l): # 文字 l と同時に 1 になれない文字
        if l not in s.nb:
            R = s.T.indices[s.T.indptr[l]:s.T.indptr[l + 1]]; s.nb[l] = np.unique(np.concatenate([s.C[r] for r in R])) if len(R) else np.zeros(0, np.int64)
            if len(s.nb) > 20000: s.nb.clear(); return s.nbr(l)
        return s.nb[l]
    def pick(s, x, lo, up, K): # 節の LP の値で、分数の文字の多いクリークを出どころごとに
        n = s.n; v = np.concatenate([x, 1 - x]); fr = np.concatenate([up > lo] * 2); f = ((v > 1e-6) & (v < 1 - 1e-6) & fr)
        if s.M is None: return []
        nf = s.M @ f.astype(float); T = s.M @ (v * fr); by = {}
        for k in np.argsort(-(nf + np.minimum(T, 1)), kind="stable"):
            if nf[k] < 2 or len(s.C[k]) < 3: 
                if nf[k] < 2: break
                continue
            L = by.setdefault(s.src[k], [])
            if len(L) < K: L.append((s.C[k], float(T[k])))
            elif all(len(z) >= K for z in by.values()) and len(by) >= len(set(s.src)): break
        s.nfrac = (int(((T > 1e-3) & (T < 1 - 1e-3) & (nf >= 2)).sum()), int((nf >= 2).sum())); q = np.where((T > 1e-3) & (T < 1 - 1e-3) & (nf >= 2), np.minimum(T, 1 - T) * np.sqrt(nf), 0) # 和が分数のクリークの数 / 分数の文字が 2 つ以上のクリークの数
        have = {id(c) for L in by.values() for c, _ in L}
        for k in np.argsort(-q, kind="stable")[:K]: # 和が分数のものは、上で漏れても別に K 個まで拾う
            if q[k] > 0 and id(s.C[k]) not in have: by.setdefault(s.src[k], []).append((s.C[k], float(T[k])))
        out = [(c[fr[c]], t, sr) for sr, L in by.items() for c, t in L]; known = {c.tobytes() for c, _, _ in out}; F = np.flatnonzero(f); F = F[np.argsort(-v[F], kind="stable")]; mg = []
        for l in F[:60]: # 合わせ: 分数の文字から、LP の値の大きい順に広げる。そのあと値 0 の文字も足す
            cand = s.nbr(l); cand = cand[fr[cand] & (cand != l)]; cl = [l]
            while len(cand):
                w = cand[np.argmax(v[cand] + 1e-9 * (len(cand) - np.arange(len(cand))))]; cl.append(w)
                if len(cl) > 300: break
                cand = np.intersect1d(cand, s.nbr(w), assume_unique=True); cand = cand[cand != w]
            c = np.sort(np.array(cl)); cf = c[f[c]]
            if len(c) >= 3 and len(cf) >= 2 and c.tobytes() not in known and not any(np.isin(c, s.C[r]).all() for r in s.T.indices[s.T.indptr[l]:s.T.indptr[l + 1]]): known.add(c.tobytes()); mg.append((c, float(v[c].sum()), "合わせ"))
        mg.sort(key=lambda e: -min(e[1], 1)); return out + mg[:K]
def splits(c, x, cost, dj, n): # 並べ方ごとに、LP の値の和が全体の半分に近い所と、0.5 に近い所 (名前に「0.5」。全部が A になってもよい) で 2 つに
    v = np.where(c < n, x[c % n], 1 - x[c % n]); sg = np.where(c < n, 1.0, -1.0); T = v.sum(); R = {}
    for nm, key in (("列の順", c % n), ("目的", sg * cost[c % n]), ("被約費用", sg * dj[c % n]), ("LP", -v)):
        if nm in ("目的", "被約費用") and np.ptp(key) < 1e-12: continue
        o = np.argsort(key, kind="stable"); cs = np.cumsum(v[o])
        for tag, q in ((nm, int(np.argmin(np.abs(cs[:-1] - T / 2)))), (nm + "0.5", int(np.argmin(np.abs(cs - 0.5))))):
            if cs[q] < 1e-6 or cs[q] > 1 - 1e-6: continue
            A = np.sort(c[o[:q + 1]]); R.setdefault(A.tobytes(), (A, np.setdiff1d(c, A), []))[2].append(tag)
    if 1e-3 < T < 1 - 1e-3: R.setdefault(np.sort(c).tobytes(), (np.sort(c), c[:0], []))[2].append("全体") # クリーク全体の和で 0 か 1 か
    return list(R.values())
def propagate(M, Mc, rlo, rup, lo, up, isint, L, n, mn, mx): # 文字 L を全部 0 にしたとき、1 回の行の伝播で決まる整数の列の数 (L 自身は除く)
    if not len(L): return 0
    J = L % n; l1, u1 = lo.copy(), up.copy(); one = L >= n; u1[J[~one]] = lo[J[~one]]; l1[J[one]] = up[J[one]]
    R = np.unique(np.concatenate([Mc.indices[Mc.indptr[j]:Mc.indptr[j + 1]] for j in J])); S = M[R]; r = np.repeat(np.arange(len(R)), np.diff(S.indptr)); a, j = S.data, S.indices
    with np.errstate(invalid="ignore"):
        al, au = np.where(a > 0, a * l1[j], a * u1[j]), np.where(a > 0, a * u1[j], a * l1[j]); amn, amx = np.bincount(r, al, len(R)), np.bincount(r, au, len(R)); d = np.abs(a) * (u1[j] - l1[j])
        q = ((al + d - al + amn[r] > rup[R][r] + 1e-6) | (amx[r] - d < rlo[R][r] - 1e-6)) & isint[j] & (d > 0) & (u1[j] - l1[j] <= 1)
    return int(len(np.unique(j[q])))

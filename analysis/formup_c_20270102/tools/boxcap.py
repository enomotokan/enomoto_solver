"""「箱の詰め × 時刻」の選びの組から、時刻ごとの容量の行を作る (問題名は使わない)。
選びの行 Σ b ≥ 1 の各 b が「b = 1 なら x_v ≥ x_u + d」の大 M の行 1 本を持つとき、
 軸 = 大 M の行でつながる列の組、品物 = 各軸で同じ選びの行の組に出る列、長さ = その品物から出る d の最小。
軸のうち 1 本を時刻、残りを場所 (範囲が有限) とみて、場所の広さの割合 a_i の和が、どの時刻でも 1 以下。
時刻の 0-1 列 z_{i,τ} (τ = 0..H−1) と「H 以後」の列 z_{i,H} を足す:
  Σ_τ z = 1、s_i ≥ l + Σ τ z_{i,τ}、各 t で Σ_i a_i Σ_{t−q_i<τ≤t} z_{i,τ} ≤ 1。
使い方: python3 boxcap.py 入力.mps 出力.mps [H]"""
import sys, collections, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "presgap_20270102/tools"))
from lib import *


def find(m):
    A = m['A'].tocsr(); B = m['I'] & (m['lb'] == 0) & (m['ub'] == 1); n = A.shape[1]; rl, ru = m['rl'], m['ru']
    diff = collections.defaultdict(list); arc = {}; sel = []
    for i in range(A.shape[0]):
        s, e = A.indptr[i:i + 2]; j = A.indices[s:e]; v = A.data[s:e]
        for g, r in ((1, ru[i]), (-1, -rl[i])):
            if not np.isfinite(r) or abs(r) >= 1e20: continue
            w = g * v
            if len(j) == 2 and not B[j].any() and w[0] == -w[1]:   # a(x_u − x_v) ≤ r → x_v ≥ x_u − r/a
                u, x = (j[0], j[1]) if w[0] > 0 else (j[1], j[0]); diff[u].append((x, -r / abs(w[0])))
            elif len(j) == 3 and B[j].sum() == 1:
                k = int(np.where(B[j])[0][0]); o = [q for q in range(3) if q != k]
                if w[o[0]] != -w[o[1]]: continue
                u, x = (o[0], o[1]) if w[o[0]] > 0 else (o[1], o[0]); val = int(w[k] > 0); d = (max(w[k], 0) - r) / abs(w[u]); b = (int(j[k]), val)
                arc[b] = None if b in arc else (int(j[u]), int(j[x]), float(d))
            elif len(j) <= 200 and B[j].all() and (abs(w) == 1).all() and r == -1 + (w > 0).sum(): sel.append(tuple(sorted((int(a), int(y < 0)) for a, y in zip(j, w))))
    sel += [((b, 0), (b, 1)) for b, v in arc if v and (b, 0) in arc]
    # 終わりの列をまとめる: 終わり ≥ 始め + p (差の行 1 本だけ) で、弧の根元が終わりの列のとき、始めの列へ移す
    back = {}
    for u, L in diff.items():
        for x, d in L: back[x] = None if x in back else (u, d)
    tail = {a[0] for a in arc.values() if a}; head = {a[1] for a in arc.values() if a}
    for b, a in list(arc.items()):
        if a and a[0] not in head and back.get(a[0]): u, d = back[a[0]]; arc[b] = (int(u), a[1], a[2] + d)
    sel = [r for r in set(sel) if all(arc.get(b) for b in r)]
    par = {}
    def f(x):
        while par.setdefault(x, x) != x: par[x] = par[par[x]]; x = par[x]
        return x
    for r in sel:
        for b in r: par[f(arc[b][0])] = f(arc[b][1])
    col = collections.defaultdict(set); ok = []
    for r in sel:
        ax = collections.defaultdict(set)
        for b in r: u, v, d = arc[b]; ax[f(u)] |= {u, v}
        if all(len(x) == 2 for x in ax.values()): ok.append((r, {k: tuple(x) for k, x in ax.items()}))
    for q, (r, ax) in enumerate(ok):
        for x in ax.values():
            for y in x: col[y].add(q)
    item = collections.defaultdict(dict)
    for y, s in col.items(): item[frozenset(s)][f(y)] = y
    return arc, ok, item, f


def model(m):
    """品物の組ごとに (軸の列の表, 長さ, 互いに離れる対)"""
    arc, ok, item, f = find(m); out = []
    of = {y: k for k, (s, d) in enumerate(item.items()) for y in d.values()}; I = [d for d in item.values()]
    grp = collections.defaultdict(lambda: [set(), {}])
    for r, ax in ok:
        pr = {frozenset(of.get(y, -1) for y in x) for x in ax.values()}
        if len(pr) != 1 or len(next(iter(pr))) != 2 or -1 in next(iter(pr)): continue
        key = frozenset(ax); P, ln = grp[key]; P.add(next(iter(pr)))
        for b in r:
            u, v, d = arc[b]; k = (of[u], f(u)); ln[k] = min(ln.get(k, math.inf), d)
    return I, grp


def build(m, H=None, log=print):
    I, grp = model(m); new = dict(m); add = []; n0 = m['A'].shape[1]; cols = []; zs = {}
    for axes, (P, ln) in grp.items():
        al = sorted({i for p in P for i in p}); log('組: 軸', len(axes), '品物', len(al), '対', len(P))
        for its in cliques(P):
            one(m, I, axes, its, ln, H, log, add, cols, n0, zs)
    return finish(m, new, add, cols, n0, log)


def cliques(P):
    """対のグラフを、対がそろった組 (貪欲に広げる) で覆う"""
    nb = collections.defaultdict(set); left = set(P); out = []
    for p in P: a, b = p; nb[a].add(b); nb[b].add(a)
    for p in sorted(P, key=sorted):
        if p not in left: continue
        K = set(p); C = set.intersection(*(nb[v] for v in K))
        while C: v = max(sorted(C), key=lambda v: (sum(frozenset((v, w)) in left for w in K), len(nb[v] & C))); K.add(v); C &= nb[v]
        left -= {frozenset((a, b)) for a in K for b in K if a < b}
        if len(K) > 2: out.append(sorted(K))
    return out


def one(m, I, axes, its, ln, H, log, add, cols, n0, zs):
    """品物の組 1 つ分の行を add に足す"""
    its = [i for i in its if all(a in I[i] for a in axes)]
    if len(its) < 3: return
    W = {}
    for a in axes: lo = min(m['lb'][I[i][a]] for i in its); hi = max(m['ub'][I[i][a]] + ln.get((i, a), 0) for i in its); W[a] = (lo, hi - lo)
    # 時刻の軸: 範囲が無限の軸 (1 本だけ)。なければ、どの軸も 1 本ずつ時刻とみる
    T = [a for a in axes if not W[a][1] < 1e6]
    if len(T) > 1 or any(not np.isfinite(W[a][0]) for a in axes): log('  時刻の軸が決まらない', {a: W[a] for a in axes}); return
    for t in T or sorted(axes):
        spc = [a for a in axes if a != t]
        ar = {i: float(np.prod([max(0., ln.get((i, a), 0)) / W[a][1] for a in spc])) for i in its}; q = {i: ln.get((i, t), 0) for i in its}; l = W[t][0]
        log('  場所', [W[a] for a in spc], '広さの和', round(sum(ar.values()), 4), '仕事の和', round(sum(ar[i] * q[i] for i in its), 3))
        # 時刻の刻み: 長さの最大公約数
        g = 0
        for v in q.values(): g = math.gcd(g, int(round(v))) if abs(v - round(v)) < 1e-9 else 0
        if g < 1: log('  長さが整数でない'); continue
        h = H or int(math.ceil(sum(ar[i] * q[i] for i in its) / g)) + int(max(q.values()) / g)
        if W[t][1] < 1e6: h = min(h, int(W[t][1] / g))
        log('  刻み', g, 'H', h)
        z = {}
        for i in its:
            for s in range(h + 1): z[i, s] = n0 + len(cols); cols.append(f'zt_{i}_{s}')
        for i in its:
            add.append(([(z[i, s], 1.) for s in range(h + 1)], 1., 1.))
            add.append(([(I[i][t], 1.)] + [(z[i, s], -float(s * g)) for s in range(1, h + 1)], l, INF))
        for s0 in range(h):
            r = [(z[i, s], ar[i]) for i in its for s in range(h) if s <= s0 < s + int(q[i] // g) and ar[i] > 0]
            if sum(ar[i] for i in its if any((z[i, s], ar[i]) in r for s in range(h))) > 1: add.append((r, -INF, 1. + 1e-9))


def finish(m, new, add, cols, n0, log):
    if not add: return None
    k = len(cols); A = m['A'].tocoo(); mm = A.shape[0]
    R = [mm + i for i, (r, _, _) in enumerate(add) for _ in r]; C = [c for r, _, _ in add for c, _ in r]; V = [v for r, _, _ in add for _, v in r]
    new['A'] = sp.csc_matrix((np.r_[A.data, V], (np.r_[A.row, R], np.r_[A.col, C])), shape=(mm + len(add), n0 + k))
    new['rl'] = np.r_[m['rl'], [a[1] for a in add]]; new['ru'] = np.r_[m['ru'], [a[2] for a in add]]
    new['lb'] = np.r_[m['lb'], np.zeros(k)]; new['ub'] = np.r_[m['ub'], np.ones(k)]; new['c'] = np.r_[m['c'], np.zeros(k)]; new['I'] = np.r_[m['I'], np.ones(k, bool)]
    new['cn'] = list(m['cn']) + cols; new['rn'] = list(m['rn']) + [f'zr_{i}' for i in range(len(add))]; log('足した行', len(add), '列', k); return new


if __name__ == '__main__':
    import time
    m = read(sys.argv[1]); t = time.time(); r = build(m, int(sys.argv[3]) if len(sys.argv) > 3 else None); print('秒', round(time.time() - t, 2))
    if r: print('LP', lp(m)[0], '→', lp(r)[0]); write(r, sys.argv[2])

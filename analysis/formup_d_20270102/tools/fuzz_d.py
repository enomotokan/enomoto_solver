"""手 d (重なった切り替えのまとめ) の照合: 乱数の小問題で、元とまとめた形の最適値 (HiGHS の MIP) が同じか。python3 fuzz_d.py 件数 種
切り替えの組 1〜3 (1 組 2〜3 本)、流れ 3〜8 本 (連続か整数)、組ごとに「Σ_F 流れ − M z ≤ 0」「Σ_G 流れ + M z ≤ M」の行 (向きは乱数で ≥ に直す)を写す。
目的: 流れは −3..3、切り替えは、そろう場合 (全部 ≥0 か全部 ≤0) とそろわない場合を半々。ほかに流れの行を 1〜3 本。
負の対照: 符号のそろわない組を無理にまとめた形 (FORCE) で、食い違いが出ることを数える。"""
import sys, numpy as np, scipy.sparse as sp
from lib import *
import dupsw; dupsw.VERB = False
def mip(m):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.passModel(toh(m)); h.run()
    st = h.modelStatusToString(h.getModelStatus()); return (round(h.getInfo().objective_function_value, 6) if st == 'Optimal' else st)
N, seed = int(sys.argv[1]), int(sys.argv[2]); rng = np.random.default_rng(seed); bad = hit = 0; neg = negbad = 0
for it in range(N):
    nf = int(rng.integers(3, 9)); ng = int(rng.integers(1, 4)); sizes = [int(rng.integers(2, 4)) for _ in range(ng)]; nz = sum(sizes); n = nf + nz
    rows = []; Mv = float(rng.integers(2, 6))
    c = np.r_[rng.integers(-3, 4, nf).astype(float), np.zeros(nz)]; k = nf; same = rng.random() < 0.5
    for g, sz in enumerate(sizes):
        F = rng.choice(nf, int(rng.integers(1, nf)), replace=False); Gs = rng.choice(nf, int(rng.integers(1, nf)), replace=False)
        sg = rng.choice([1.0, -1.0]) if not same else 1.0
        for t in range(sz):
            z = k + t; c[z] = (abs(rng.integers(0, 4)) * sg) if same else float(rng.integers(-3, 4))
            for S_, vz, rhs in ((F, -Mv, 0.0), (Gs, Mv, Mv)):
                r = {int(f): 1.0 for f in S_}; r[z] = vz; fl = rng.random() < 0.5
                rows.append(({a: -b for a, b in r.items()}, -rhs, INF) if fl else (r, -INF, rhs))
        k += sz
    for _ in range(int(rng.integers(1, 4))):
        S_ = rng.choice(nf, int(rng.integers(1, nf + 1)), replace=False); r = {int(f): float(rng.integers(1, 3)) for f in S_}; rows.append((r, float(rng.integers(0, 4)), INF))
    R, Cc, V = [], [], []
    for i, (r, l, u) in enumerate(rows):
        for a, b in r.items(): R.append(i); Cc.append(a); V.append(b)
    Ic = rng.random(nf) < 0.3
    m = dict(A=sp.csc_matrix((V, (R, Cc)), shape=(len(rows), n)), c=c, lb=np.zeros(n), ub=np.r_[np.full(nf, 4.0), np.ones(nz)], rl=np.array([r[1] for r in rows]), ru=np.array([r[2] for r in rows]), I=np.r_[Ic, np.ones(nz, bool)], cn=None, rn=None)
    q, sub = dupsw.merge(m); a, b = mip(m), mip(q)
    if sub: hit += 1
    if not (a == b or (isinstance(a, float) and isinstance(b, float) and abs(a - b) <= 1e-5 * max(1, abs(a)))): bad += 1; print('食い違い', it, a, b, sub)
    # 負の対照: 目的の符号を無視してまとめる
    m2 = dict(m); m2['c'] = m['c'].copy(); orig_sgn = dupsw.merge.__globals__
    import types
    saved = None
    # 符号の鍵を消すため、全部の切り替えの目的を 0 にした問題でまとめ方を決め、元の目的でまとめた形を作る
    mz = dict(m); mz['c'] = np.where(np.arange(n) >= nf, 0.0, m['c']); qz, subz = dupsw.merge(mz)
    if subz and any((m['c'][x] > 0) != (m['c'][y] > 0) or (m['c'][x] < 0) != (m['c'][y] < 0) for x, y in subz.items()):
        cols = [j for j in range(n) if j not in subz]; cc = m['c'].copy()
        for x, y in subz.items(): cc[y] += cc[x]
        qf = dict(qz); qf['c'] = cc[cols]; neg += 1; r_ = mip(qf); negbad += not (r_ == a or (isinstance(a, float) and isinstance(r_, float) and abs(a - r_) <= 1e-5 * max(1, abs(a))))
print(f'件数 {N} まとめが起きた {hit} 食い違い {bad} | 負の対照 (符号のそろわない組を無理にまとめた) {neg} 件中 食い違い {negbad}')

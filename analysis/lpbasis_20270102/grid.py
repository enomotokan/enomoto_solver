"""並びで消去の詰まりが変わる訳の小さい例: k×k の格子 (5 点差分、cont1・cont11 の塊と同じ形) の L の非零の数を、
列の順を固定した消去 (元の並び・乱数の並べ替え) と、詰まり具合で選ぶ消去 (最小次数、どちらの並びから始めても) で比べる。
固定順では、途中まで (列の何割か) の非零も出す: 乱数の順は格子がつながる所 (点の約 59%) から急に詰まる。"""
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sl
def grid(k):
    d = sp.diags([-1, 2, -1], [-1, 0, 1], (k, k)); return (sp.kron(d, sp.eye(k)) + sp.kron(sp.eye(k), d)).tocsc()
def col(a, spec):
    l = sl.splu(a, permc_spec=spec, diag_pivot_thresh=0.0, options=dict(SymmetricMode=True)).L; return np.diff(l.indptr)
print("k | 固定・元の並び | 固定・乱数 2 種 | 最小次数・元 | 最小次数・乱数 2 種 | 消去の手間 (Σ列の長さ^2) 元・乱数・最小次数")
for k in (20, 40, 80, 120):
    a = grid(k); n = k * k; P = [np.random.default_rng(s).permutation(n) for s in (1, 2)]; q = [a[p][:, p].tocsc() for p in P]
    f0 = col(a, "NATURAL"); f = [col(x, "NATURAL") for x in q]; m0 = col(a, "MMD_AT_PLUS_A"); m = [col(x, "MMD_AT_PLUS_A") for x in q]; w = lambda c: f"{(c.astype(float)**2).sum():.1e}"
    print(k, f0.sum(), [int(x.sum()) for x in f], m0.sum(), [int(x.sum()) for x in m], w(f0), w(f[0]), w(m0), sep=" | ")
    if k == 120: print("乱数の順で、列を前から何割進めた所までの手間の割合:", {f"{int(t*100)}%": round(float((f[0][:int(n*t)].astype(float)**2).sum() / (f[0].astype(float)**2).sum()), 4) for t in (.5, .6, .7, .8, .9, 1)})

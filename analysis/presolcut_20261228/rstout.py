"""再スタートの書き出し (rst.py の KEEP) を順に見て、最適解の点が初めて外れる所を出す: python rstout.py <KEEP/問題_種> <最適値 (最小化形)> [秒]
まず最初の前処理の後の問題で、整数列を .sol に近づけた最適値以下の点 z を作り (双対の縮約での置き換えを吸収)、z が r1・q1・r2・… で破る列の境界と行を出す"""
import sys
from pathlib import Path
import highspy, numpy as np, scipy.sparse as sp
D, opt = Path(sys.argv[1]), float(sys.argv[2]); tl = float(sys.argv[3]) if len(sys.argv) > 3 else 60; tol = 1e-6 * max(1, abs(opt))


def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", tl); h.readModel(str(f)); lp = h.getLp()
    a = lp.a_matrix_; A = sp.csc_matrix((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(lp.num_row_, lp.num_col_)).tocsr()
    v = lambda *k: [np.array(getattr(lp, i)) for i in k]
    return h, lp, A, *v("col_lower_", "col_upper_", "row_lower_", "row_upper_", "col_cost_"), np.array([int(i) for i in lp.integrality_]) == 1


def near(f, x):
    """f の中で、目的が最適値以下の点のうち x に近いもの"""
    h, lp, A, lo, up, rl, ru, c, ig = load(f); n = lp.num_col_; ix = np.arange(n, dtype=np.int32)
    nz = np.nonzero(c)[0].astype(np.int32); h.addRow(-highspy.kHighsInf, opt + tol - lp.offset_, len(nz), nz, c[nz])
    y = np.round(x); k = np.nonzero(ig & (lo < up) & (lo <= y) & (y <= up))[0].astype(np.int32); h.changeColsCost(n, ix, np.zeros(n))
    h.changeColsBounds(len(k), k, y[k], y[k]); h.run()
    if h.getInfo().primal_solution_status != 2:
        h.changeColsBounds(len(k), k, lo[k], up[k]); h.changeColsCost(n, ix, np.where(ig & (lo < up), np.where(y <= lo, 1.0, np.where(y >= up, -1.0, 0.0)), 0.0))
        h.clearSolver(); h.run()
    if h.getInfo().primal_solution_status != 2: return None, str(h.getModelStatus())
    z = np.array(h.getSolution().col_value); z[ig] = np.round(z[ig]); return z, "ok"


def out(f, z):
    h, lp, A, lo, up, rl, ru, c, ig = load(f); a = A @ z; v = np.maximum(rl - a, a - ru); s = 1e-6 * np.maximum(1, np.abs(a)); w = np.maximum(lo - z, z - up); b = np.nonzero(w > 1e-6)[0]; r = np.nonzero(v > s)[0]
    q = f"目的 {c @ z + lp.offset_:.6f} 外れた列 {len(b)} (整数 {ig[b].sum()}) 破れた行 {len(r)}/{lp.num_row_}"
    for j in b[:4]: q += f"\n      x{j} = {z[j]:g} 範囲 [{lo[j]:g}, {up[j]:g}] 整数 {int(ig[j])}"
    for i in r[np.argsort(-v[r])][:3]: t = A[i]; q += f"\n      行 {i} 破れ {v[i]:.3g} [{rl[i]:g}, {ru[i]:g}] 活動量 {a[i]:g} 項 {[(int(j), round(float(e), 6)) for j, e in zip(t.indices, t.data)][:8]} 長さ {t.nnz}"
    return len(b) + len(r), q


def drop(prev, f, z):
    """再スタートや求解の前に、固定された列が抜かれて番号が詰まることがある (mod.rs の drop_fixed): 列数が前の問題の自由な列の数と同じなら写す"""
    n, m = load(f)[1].num_col_, len(z)
    if n == m: return z
    lo, up = load(prev)[3:5]; k = lo < up
    if k.sum() != n: sys.exit(f"列の対応が分からない {prev.name} {m} (自由 {k.sum()}) -> {f.name} {n}")
    return z[k]


z, st = near(D / "p.mps", np.loadtxt(D / "x.txt")); print("== ", D.name, "前処理の後:", st)
if z is not None:
    k, prev = 1, D / "p.mps"
    while (D / f"a_r{k}.mps").exists():
        for w in "rq":
            f = D / f"a_{w}{k}.mps"
            if not f.exists(): continue
            z = drop(prev, f, z); prev = f; n, q = out(f, z); print(f"  {w}{k}: {'残る' if not n else '外れた'} {q}", flush=True)
            if n:
                z, st = near(f, z); print(f"     最適値以下の別の点: {st}", flush=True)
                if z is None: sys.exit()
        k += 1

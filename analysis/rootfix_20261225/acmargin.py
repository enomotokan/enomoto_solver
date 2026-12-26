"""机上: 費用 0 の内点法の双対で固定できる列が、余裕の取り方でどう変わるか。python3 acmargin.py dump のディレクトリ
y は最大の絶対値で 1 に揃える。余裕 0 = いまの形 (−L と相対 1e-9)。余裕 T = 行を 1e-6 まで破る点も切らない (g + 1e-6 × Σ|y_i|、列の境界も同じだけ)。"""
import glob, re, sys, numpy as np, highspy
np.seterr(all="ignore")
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); return h
d = sys.argv[1]; f = sorted(glob.glob(f"{d}/cutlp_r*.mps"), key=lambda f: int(re.search(r"cutlp_r(\d+)", f)[1]))[-1]
h = load(f); q = load(f"{d}/pre.mps").getLp(); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; integ = np.array([int(x) for x in q.integrality_]) == 1
A = lp.a_matrix_; val, idx = np.array(A.value_), np.array(A.index_); col = np.repeat(np.arange(n), np.diff(np.array(A.start_)))
lo, up, rl, ru = map(np.array, (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_))
h.changeColsCost(n, np.arange(n, dtype=np.int32), np.zeros(n)); h.setOptionValue("solver", "ipm"); h.setOptionValue("run_crossover", "off"); h.run()
y = np.array(h.getSolution().row_dual); y = np.where((y > 0) & ~np.isfinite(rl), 0, y); y = np.where((y < 0) & ~np.isfinite(ru), 0, y); print("最大の |y|", np.abs(y).max()); y /= max(np.abs(y).max(), 1e-300)
r = -np.bincount(col, val * y[idx], n); ab = np.bincount(col, np.abs(val * y[idx]), n); b = np.where(r > 0, lo, up)
bad = ~np.isfinite(b) & (np.abs(r) > 1e-12); tb = np.where(np.isfinite(b), b, 0); rb = np.where(y > 0, rl, ru); rb = np.where(np.isfinite(rb) & (y != 0), rb, 0)
L = (y * rb).sum() + (r * tb).sum(); g = -L + 1e-9 * (np.abs(y * rb).sum() + np.abs(r * tb).sum()) + 1e-9
fl = 2.3e-16 * 8 * (np.abs(y * rb).sum() + (ab * np.where(np.isfinite(np.maximum(abs(lo), abs(up))), np.maximum(abs(lo), abs(up)), 0)).sum())
w = up - lo; free = integ & (w > 0.5); T = 1e-6 * (np.abs(y).sum() + np.abs(r[~(free)]).sum())
for t, gg in (("いま", g), ("丸めの上界を足す", g + fl), ("許容 T を足す", g + T)): print(f"{t}: ギャップ {gg:.3g} 固定 {int((free & (np.abs(r) > gg)).sum())}")
a = np.abs(r[free & (np.abs(r) > g)]); print("無限の境界で外れる列", int(bad.sum()), " 固定する列の |d| 分位 (0,1,50%)", np.quantile(a, [0, .01, .5]) if len(a) else None, f"Σ|y| {np.abs(y).sum():.3g} 丸め {fl:.3g}")

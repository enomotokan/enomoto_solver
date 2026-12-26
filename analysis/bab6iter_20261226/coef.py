"""LP の係数・費用の幅と ±1 の割合、行の中・列の中の幅: python3 coef.py <MPS> ..."""
import sys, os, numpy as np, highspy
for f in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); lp = h.getLp(); a = lp.a_matrix_
    v = np.abs(np.array(a.value_)); s = np.array(a.start_); i = np.array(a.index_); m, n = lp.num_row_, lp.num_col_; k = v > 0; v = v[k]; 
    j = (np.repeat(np.arange(len(s) - 1), np.diff(s)))[k]; i = i[k]; 
    if "Row" in str(a.format_): i, j = j, i
    def rg(ix, N):
        lo = np.full(N, np.inf); hi = np.zeros(N); np.minimum.at(lo, ix, v); np.maximum.at(hi, ix, v); q = hi > 0; return hi[q] / lo[q]
    r, c = rg(i, m), rg(j, n); w = np.abs(np.array(lp.col_cost_)); w = w[w > 0]
    print(f"{os.path.basename(f):26s} 係数 {v.min():.1e}〜{v.max():.1e} ±1 {np.mean(v==1):.2f} | 行内の幅 >1 の行 {np.mean(r>1):.2f} 最大 {r.max():.1e} | 列内 >1 {np.mean(c>1):.2f} 中央 {np.median(c):.1e} 最大 {c.max():.1e} | 費用 {(w.min() if len(w) else 0):.1e}〜{(w.max() if len(w) else 0):.1e} 非零 {len(w)/n:.2f}", flush=True)

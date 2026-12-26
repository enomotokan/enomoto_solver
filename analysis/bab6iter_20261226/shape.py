"""LP の MPS の形を並べる: python3 -I shape.py <MPS> ... 。固定列 (上下限が同じ) は外して数える。
行は 組 (係数が全部 1、右辺 1 の等式 = 分割・不等式 = 詰め込み)・変数上界 (2 本)・ほかに分ける。"""
import collections, sys, numpy as np, highspy
print("| LP | 行 | 列 | 非零 | 等式 | 分割 (=1) | 詰め込み (<=1) | 2 本の行 | ほか等式 / 不等式 | 1 列の行だけの列 | 平均の列の非零 | 係数の種類 (最多 5) |"); print("|---|" + "---:|" * 10 + "---|")
for f in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_; st = np.array(lp.a_matrix_.start_); ix = np.array(lp.a_matrix_.index_); v = np.array(lp.a_matrix_.value_); c = np.repeat(np.arange(n), np.diff(st)) 
    fr = np.array(lp.col_lower_) < np.array(lp.col_upper_); k = fr[c]; ix, v, c = ix[k], v[k], c[k]
    fixv = np.array(lp.col_lower_)
    L, U = np.array(lp.row_lower_), np.array(lp.row_upper_)
    k0 = np.repeat(np.arange(n), np.diff(st)); act = np.zeros(m); q = ~fr[k0]; np.add.at(act, np.array(lp.a_matrix_.index_)[q], np.array(lp.a_matrix_.value_)[q] * fixv[k0[q]]); L, U = L - act, U - act
    r = np.bincount(ix, minlength=m); one = np.bincount(ix[v == 1], minlength=m) == r; live = r > 0
    eq = (L == U) & live; part = eq & one & (U == 1); pack = ~eq & one & (U == 1) & (r > 2) & live; two = ~eq & (r == 2)
    cc = np.bincount(c, minlength=n)[fr]; kinds = collections.Counter(np.round(np.abs(v), 6)).most_common(5)
    print(f"| {f.split('/')[-1][:-4]} | {live.sum()} | {fr.sum()} | {len(v)} | {eq.sum()} | {part.sum()} | {pack.sum()} | {two.sum()} | {(eq&~part).sum()} / {(live&~eq&~pack&~two).sum()} | {(cc<=1).sum()} | {cc.mean():.2f} | {' '.join('%g:%d' % x for x in kinds)} |", flush=True)

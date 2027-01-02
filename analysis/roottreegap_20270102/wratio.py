"""根の終わりの LP の単体表の行で、基底逆行列の行の重みの比 (最大 / 最小) の散らばり: python3 wratio.py <接頭辞> … → wratio.jsonl。当方は比 1e6 超の行からカットを作らない (separation.rs の tab_weight_reject)。
重みは LP の行の単位で変わるので、行を最大係数で割った形 (scaled) と、行の余裕の 2 進の単位を入れない素の形 (raw) の両方。dropped_first = HiGHS と同じく、重み × 行の最大係数が 1e-6 以下の行を先に外した後の比。LP の基底は HiGHS のものなので、当方の基底とは違う。"""
import sys, json, numpy as np, highspy
for pre in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(pre + "_pool.mps"); lp = h.getLp(); I = np.array([int(t) for t in lp.integrality_]) == 1; n, m = lp.num_col_, lp.num_row_
    for j in np.where(I)[0]: h.changeColIntegrality(int(j), highspy.HighsVarType.kContinuous)
    h.run(); x = np.array(h.getSolution().col_value); _, B = h.getBasicVariables(); B = np.array(B); A = lp.a_matrix_; rm = np.zeros(m)
    st, idx, val = np.array(A.start_), np.array(A.index_), np.abs(np.array(A.value_))
    if A.format_ == highspy.MatrixFormat.kColwise: np.maximum.at(rm, idx, val)
    else: np.maximum.at(rm, np.repeat(np.arange(m), np.diff(st)), val)
    R = []
    for r, k in enumerate(B):
        if k < 0 or not I[k]: continue
        f = x[k] - np.floor(x[k])
        if not 1e-3 < f < 1 - 1e-3: continue
        w = np.abs(np.array(h.getBasisInverseRow(r)[1])); q = []; v = (w * rm)[w * rm > 1e-6]; drop = [v.max() / v.min() if len(v) else np.inf, v.max() if len(v) else 0, len(v)]
        for v in (w, w * rm): v = v[v > 1e-9 * v.max()]; q.append(v.max() / v.min())
        R.append(q + drop)
    R = np.array(R); o = dict(pre=pre.split("/")[-1], z=h.getInfo().objective_function_value, nfrac=len(R), raw={f"1e{a}": int((R[:, 0] > 10.0 ** a).sum()) for a in (2, 4, 6, 8)}, dropped_first={f'1e{a}': int((R[:, 2] > 10.0 ** a).sum()) for a in (2, 4, 6, 8)}, wmax_med=float(np.median(R[:, 3])), wmax_max=float(R[:, 3].max()), rows_med=float(np.median(R[:, 4])), scaled={f"1e{a}": int((R[:, 1] > 10.0 ** a).sum()) for a in (2, 4, 6, 8)}) if len(R) else dict(pre=pre.split("/")[-1], nfrac=0)
    print(json.dumps(o), flush=True); open("wratio.jsonl", "a").write(json.dumps(o) + "\n")

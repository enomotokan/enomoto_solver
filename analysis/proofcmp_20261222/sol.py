"""MIPLIB の解のファイル (sol/<問題>.sol.gz、miplib.zib.de/downloads/solutions/<問題>/1/) を MPS の列の順の値の並びにし、highspy で目的値と実行可能性を確かめる。
dense(p) → (値の並び, 目的値, 行の最大の違反, 整数の最大のずれ, 境界の最大の違反)。python3 sol.py で 13 問を確かめる。"""
import gzip, sys
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent; WT = D.parents[1]


def dense(p):
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(WT / ".miplib_cache" / f"{p}.mps"))
    lp = h.getLp(); n = lp.num_col_
    idx = {nm: j for j, nm in enumerate(lp.col_names_)}
    x = np.zeros(n)
    for l in gzip.open(D / "sol" / f"{p}.sol.gz", "rt"):
        t = l.split()
        if len(t) >= 2 and t[0] in idx: x[idx[t[0]]] = float(t[1])
    c = np.array(lp.col_cost_); obj = float(c @ x + lp.offset_)
    a = lp.a_matrix_; ax = np.zeros(lp.num_row_)
    st, ix, va = np.array(a.start_), np.array(a.index_), np.array(a.value_)
    for j in range(n):
        if x[j]: ax[ix[st[j]:st[j + 1]]] += va[st[j]:st[j + 1]] * x[j]
    rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    rv = float(np.max(np.maximum(rl - ax, ax - ru), initial=0))
    integ = np.array([int(v) for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(n)
    iv = float(np.max(np.abs(x[integ != 0] - np.round(x[integ != 0])), initial=0))
    bv = float(np.max(np.maximum(np.array(lp.col_lower_) - x, x - np.array(lp.col_upper_)), initial=0))
    return x, obj, rv, iv, bv


if __name__ == "__main__":
    import json
    for r in json.load(open(D / "probs.json")):
        x, obj, rv, iv, bv = dense(r["problem"])
        print(f"{r['problem']:22s} n {len(x):6d} 目的値 {obj:.10g} (最適 {r['opt']:.10g}) 行の違反 {rv:.1e} 整数のずれ {iv:.1e} 境界の違反 {bv:.1e}")

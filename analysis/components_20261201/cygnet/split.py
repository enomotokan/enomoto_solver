"""前処理の後の問題 (MPS) を、自由な列を行でつないだ連結成分ごとの MPS に分ける。

使い方: python split.py 入力.mps 出力の接頭辞
固定列 (lo == up) は成分に入れず、その目的の寄与を定数として出す。成分は列数の大きい順に 0, 1, ... と番号を振る。
各成分の目的に定数は含めない (元の最適値 = 定数 + 各成分の最適値の和)。
"""
import json
import sys

import highspy
import numpy as np


def main():
    src, out = sys.argv[1], sys.argv[2]
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.readModel(src)
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    a = lp.a_matrix_
    start, index, value = np.array(a.start_), np.array(a.index_), np.array(a.value_)
    lo, up, cost = np.array(lp.col_lower_), np.array(lp.col_upper_), np.array(lp.col_cost_)
    rlo, rup = np.array(lp.row_lower_), np.array(lp.row_upper_)
    integ = list(lp.integrality_)
    free = lo < up
    const = float(lp.offset_ + np.sum(cost[~free] * lo[~free]))
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # 行ごとの自由な列 (列方向の格納なので、行 → 最初の自由な列を覚えてつなぐ)
    first = [-1] * m
    for j in range(n):
        if not free[j]:
            continue
        for k in range(start[j], start[j + 1]):
            i = index[k]
            if first[i] < 0:
                first[i] = j
            else:
                ra, rb = find(first[i]), find(j)
                if ra != rb:
                    parent[ra] = rb
    comps = {}
    for j in range(n):
        if free[j]:
            comps.setdefault(find(j), []).append(j)
    comps = sorted(comps.values(), key=len, reverse=True)
    cid = np.full(n, -1)
    for c, cols in enumerate(comps):
        cid[cols] = c
    info = {"const": const, "n_fixed": int((~free).sum()), "components": []}
    for c, cols in enumerate(comps):
        cols = np.array(cols)
        loc = {j: t for t, j in enumerate(cols)}
        rows = sorted({int(index[k]) for j in cols for k in range(start[j], start[j + 1])})
        rloc = {i: t for t, i in enumerate(rows)}
        # 行の右辺から、この行に入る固定列の寄与を引く
        shift = np.zeros(len(rows))
        st, ix, vl = [0], [], []
        for j in cols:
            for k in range(start[j], start[j + 1]):
                ix.append(rloc[int(index[k])])
                vl.append(value[k])
            st.append(len(ix))
        for j in np.nonzero(~free)[0]:
            for k in range(start[j], start[j + 1]):
                i = int(index[k])
                if i in rloc:
                    shift[rloc[i]] += value[k] * lo[j]
        g = highspy.Highs()
        g.setOptionValue("output_flag", False)
        sub = highspy.HighsLp()
        sub.num_col_, sub.num_row_ = len(cols), len(rows)
        sub.col_cost_ = cost[cols]
        sub.col_lower_, sub.col_upper_ = lo[cols], up[cols]
        sub.row_lower_ = rlo[rows] - shift
        sub.row_upper_ = rup[rows] - shift
        sub.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        sub.a_matrix_.start_, sub.a_matrix_.index_, sub.a_matrix_.value_ = st, ix, vl
        sub.a_matrix_.num_col_, sub.a_matrix_.num_row_ = len(cols), len(rows)
        sub.integrality_ = [integ[j] for j in cols]
        g.passModel(sub)
        f = f"{out}_c{c}.mps"
        g.writeModel(f)
        nint = sum(1 for j in cols if integ[j] == highspy.HighsVarType.kInteger)
        info["components"].append({"file": f, "cols": len(cols), "int": nint, "rows": len(rows)})
    # 行が成分にまたがらないこと・自由な列を含まない行の確認
    orphan = [i for i in range(m) if first[i] < 0]
    info["rows_without_free_cols"] = len(orphan)
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()

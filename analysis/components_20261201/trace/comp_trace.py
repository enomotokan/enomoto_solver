"""前処理の前と後の成分の対応を調べる (python comp_trace.py 元.mps 前処理の後.mps)。

前処理の後の問題は ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED で書き出したもの (列の名前 C{j} の j は前処理の後の列の番号。前処理は列を
消さずに固定するので、列の数が同じなら元の列の番号と同じ)。各成分は自由な列 (下限 < 上限) を、同じ行に現れることでつないだもの。
出すもの: 前処理の後の各成分が前処理の前のどの成分に入るか (2 つ以上にまたがれば「つながった」)、前処理の前の成分のうち
前処理の後に自由な列が残らなかったもの (前処理で固定・削除された) の数と大きさ。
"""
import collections
import json
import sys

import highspy
import numpy as np


def comps(path):
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.readModel(path)
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    a = lp.a_matrix_
    start, index = np.array(a.start_), np.array(a.index_)
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_)
    free = lo < up
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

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
    names = list(lp.col_names_) if len(lp.col_names_) == n else [f"C{j}" for j in range(n)]
    cid = {}
    for j in range(n):
        if free[j]:
            cid[j] = find(j)
    return n, cid, names


def main():
    n0, c0, names0 = comps(sys.argv[1])
    n1, c1, names1 = comps(sys.argv[2])
    assert n0 == n1, (n0, n1)
    # 前処理の後の列 C{j} -> 元の列 j
    idx1 = [int(s[1:]) for s in names1]
    pre_of = collections.defaultdict(set)  # 後の成分 -> 前の成分の集合
    size1 = collections.Counter()
    for j1, r in c1.items():
        j = idx1[j1]
        size1[r] += 1
        pre_of[r].add(c0.get(j, ("fixed-before", j)))
    joined = [(size1[r], len(s)) for r, s in pre_of.items() if len(s) > 1]
    size0 = collections.Counter(c0.values())
    alive = set().union(*pre_of.values()) if pre_of else set()
    gone = sorted((size0[r] for r in size0 if r not in alive), reverse=True)
    out = {
        "before": {"components": len(size0), "free": len(c0)},
        "after": {"components": len(size1), "free": len(c1)},
        "after_components_spanning_2+_before_components": joined,
        "before_components_vanished": {"count": len(gone), "cols": sum(gone), "largest": gone[:8]},
        "before_components_alive": len(alive),
    }
    print(json.dumps(out))


if __name__ == "__main__":
    main()

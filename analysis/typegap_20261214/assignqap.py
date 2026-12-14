"""割当の構造と積の線形化が組になった問題 (qap10 の型) を数える (HEAD5 の依頼 2026-12-14、GtBL)。
使い方: python3 assignqap.py 問題 ...  (元の MPS、前処理の前)。1 問 1 行の JSON を出す。

- 割当の行: 0-1 列だけで係数がそろい (全部同じ符号・同じ大きさ)、和が 1 以下か 1 に等しい行。
- 割当の列: 割当の行にちょうど 2 本入る 0-1 列。列で行をつないだつながりを 2 色に塗り、塗れて、両方の側に 2 本以上の行があるものを
  割当の構造とする (analysis/alldiff_20261201 の detect と同じ考え。数の閾値は置かない)。
- 積の行 (割当の列と、割当でない 0-1 列 z を結ぶ行):
  - (a) 0-1 列 2〜3 本、係数 ±1 で符号が混ざる行 (z ≤ x、z ≥ x + y − 1 など)。
  - (b) 等式で右辺 0、割当の列 1 本と、それと逆の符号で同じ大きさの係数の割当でない列だけの行 (RLT の Σ_l y_ijkl = x_ij)。
- 出すもの: 割当の列の数、積の行で割当の列に結ばれる列 (z) の数、z に付く目的の重みの割合 (|c| の和の比)、割当の列のうち積の行に
  入る割合、割当の行のうち等式の割合。
"""
import json, sys
from collections import defaultdict
import highspy
import numpy as np

for name in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    h.readModel(f".miplib_cache/{name}.mps")
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    st = np.array(lp.a_matrix_.start_); ix = np.array(lp.a_matrix_.index_); va = np.array(lp.a_matrix_.value_)
    integ = np.array([int(t) != 0 for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    cl, cu, c = np.array(lp.col_lower_), np.array(lp.col_upper_), np.array(lp.col_cost_)
    rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    binc = integ & (cl >= 0) & (cu <= 1)
    rows = [[] for _ in range(m)]
    for j in range(n):
        for k in range(st[j], st[j + 1]):
            rows[ix[k]].append((j, va[k]))
    # 割当の行
    cand = np.zeros(m, bool); eqr = np.zeros(m, bool)
    for i, r in enumerate(rows):
        if len(r) < 2 or not all(binc[j] for j, _ in r):
            continue
        a0 = r[0][1]
        if any(abs(a - a0) > 1e-9 * abs(a0) for _, a in r):
            continue
        # 正規化: Σ x の上限・下限
        lo, up = (rl[i] / a0, ru[i] / a0) if a0 > 0 else (ru[i] / a0, rl[i] / a0)
        if abs(up - 1) < 1e-9 and (lo <= 1e-9 or abs(lo - 1) < 1e-9):
            cand[i] = True; eqr[i] = abs(lo - 1) < 1e-9
    colrows = defaultdict(list)
    for i in np.nonzero(cand)[0]:
        for j, _ in rows[i]:
            colrows[j].append(i)
    link = {j: rs for j, rs in colrows.items() if len(rs) == 2}
    adj = defaultdict(list)
    for j, (a, b) in link.items():
        adj[a].append((b, j)); adj[b].append((a, j))
    color = {}; acols = set(); arows = set()
    for s in list(adj):
        if s in color:
            continue
        color[s] = 0; comp = [s]; ok = True; stack = [s]; cols = set()
        while stack:
            u = stack.pop()
            for v, j in adj[u]:
                cols.add(j)
                if v not in color:
                    color[v] = 1 - color[u]; comp.append(v); stack.append(v)
                elif color[v] == color[u]:
                    ok = False
        if ok and sum(1 for u in comp if color[u] == 0) >= 2 and sum(1 for u in comp if color[u] == 1) >= 2:
            acols |= cols; arows |= set(comp)
    # 積の行
    zcols = set(); prows = 0; touched = set()
    for i, r in enumerate(rows):
        if cand[i] or not r:
            continue
        ina = [j for j, _ in r if j in acols]
        if not ina:
            continue
        out = [(j, a) for j, a in r if j not in acols]
        if 2 <= len(r) <= 3 and all(binc[j] for j, _ in r) and all(abs(abs(a) - 1) < 1e-9 for _, a in r) \
                and any(a > 0 for _, a in r) and any(a < 0 for _, a in r) and out:
            prows += 1; zcols |= {j for j, _ in out}; touched |= set(ina)
        elif rl[i] == ru[i] == 0 and len(ina) == 1 and out:
            a = dict(r)[ina[0]]
            if all(abs(b + a) < 1e-9 * abs(a) for _, b in out):
                prows += 1; zcols |= {j for j, _ in out}; touched |= set(ina)
    ctot = np.abs(c).sum()
    zw = np.abs(c[list(zcols)]).sum() / ctot if ctot > 0 and zcols else 0.0
    print(json.dumps({"problem": name, "assign_cols": len(acols), "assign_rows": len(arows),
                      "assign_eq_frac": round(float(np.mean([eqr[i] for i in arows])), 3) if arows else 0.0,
                      "prod_rows": prows, "z_cols": len(zcols), "z_obj_frac": round(float(zw), 3),
                      "assign_in_prod_frac": round(len(touched) / len(acols), 3) if acols else 0.0}), flush=True)

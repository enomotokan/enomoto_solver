"""coll2017 の問題から、クリークを使う目的の伝播 (試作 `ENOMOTO_MIP_OBJCLQ`) が効きそうな形を MPS だけで数える (ソルバーは使わない)。
使い方: python3 objclq_scan.py <問題名の一覧> <mps の置き場> > 出力 (1 行 1 問の JSON)
数えるもの (最小化形に直した費用で):
- `ising`: 費用つきの 0-1 列 y が、等式 y − Σ x_k = b (x_k は 0-1、係数 ±1 で y と逆符号、b = 0) の 1 本にだけ現れる (ほかの行には
  現れない) 列の数。前処理の列シングルトンの代入 (`ENOMOTO_MIP_INTSING`、既定 `1go`) が y を消して費用を x_k に移し、x_k は
  Σ x_k ≤ 1 のクリークになる (pigeon-10・13 の C_i = δ_i0 + δ_i1 + δ_i2 の形)。
- `ising2`: 同じ形で、y がほかの行にも現れる (pigeon の C_i は冗長な ContainerLoadingUpperBound にも現れる。前処理で冗長な行が
  消えれば代入の対象になる) 列の数。
- `pack`: 費用 < 0 の 0-1 列を 2 本以上含む set packing の行 (0-1 列だけ、係数 1、上限 1) に入る費用 < 0 の 0-1 列の数 (直接の形)。
- `ncost`: 費用が 0 でない列の数。"""
import json, sys
import highspy

names = [l.strip() for l in open(sys.argv[1]) if l.strip()]
d = sys.argv[2]
for nm in names:
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    try:
        if h.readModel(f"{d}/{nm}.mps.gz") != highspy.HighsStatus.kOk:
            print(json.dumps({"problem": nm, "err": "read"})); continue
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"problem": nm, "err": str(e)[:80]})); continue
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    sgn = -1.0 if lp.sense_ == highspy.ObjSense.kMaximize else 1.0
    c = [sgn * v for v in lp.col_cost_]
    integ = list(lp.integrality_) if len(lp.integrality_) else [highspy.HighsVarType.kContinuous] * n
    isint = [t != highspy.HighsVarType.kContinuous for t in integ]
    lo, up = list(lp.col_lower_), list(lp.col_upper_)
    isbin = [isint[j] and lo[j] >= 0 and up[j] <= 1 for j in range(n)]
    A0 = lp.a_matrix_

    class A:  # highspy の属性は読むたびに全体を写すので、1 回だけ取り出す
        start_ = list(A0.start_); index_ = list(A0.index_); value_ = list(A0.value_)
    rows = [[] for _ in range(m)]
    app = [0] * n
    for j in range(n):
        for k in range(A.start_[j], A.start_[j + 1]):
            rows[A.index_[k]].append((j, A.value_[k]))
            app[j] += 1
    rlo, rup = list(lp.row_lower_), list(lp.row_upper_)
    ising = ising2 = 0
    for j in range(n):
        if c[j] == 0 or not isbin[j]:
            continue
        for k in range(A.start_[j], A.start_[j + 1]):
            i = A.index_[k]; aj = A.value_[k]
            if rlo[i] != rup[i] or rlo[i] != 0 or abs(abs(aj) - 1) > 1e-12 or len(rows[i]) < 3:
                continue
            if all(kk == j or (isbin[kk] and abs(abs(v) - 1) <= 1e-12 and v * aj < 0) for kk, v in rows[i]):
                if app[j] == 1:
                    ising += 1
                else:
                    ising2 += 1
                break
    pack_cols = set()
    for i in range(m):
        r = rows[i]
        if rup[i] != 1 or len(r) < 2 or any(not isbin[k] or v != 1 for k, v in r):
            continue
        neg = [k for k, _ in r if c[k] < 0]
        if len(neg) >= 2:
            pack_cols.update(neg)
    print(json.dumps({"problem": nm, "n": n, "m": m, "ncost": sum(1 for v in c if v != 0), "ising": ising, "ising2": ising2, "pack": len(pack_cols)}), flush=True)

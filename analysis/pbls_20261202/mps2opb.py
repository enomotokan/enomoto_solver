"""MPS (0-1 と、上下限のある一般整数だけの問題) を OPB に直す。
python mps2opb.py 問題.mps 出力.opb 対応.json

- 0-1 の列はそのまま x{j+1}。上下限 [l, u] の一般整数の列は x = l + Σ 2^k b_k (k = 0..K-1、2^K > u − l) の 2 進で 0-1 に直し、
  2^K − 1 > u − l なら Σ 2^k b_k ≤ u − l の行を足す。幅が 2^20 を超える列・上下限のない列・連続の列があれば変換しない (終了コード 2)。
- OPB は整数の係数しか持てないので、行・目的関数の係数 (と右辺) が 10^d (d ≤ 9) 倍で整数 (誤差 1e-9 以内) になるならその倍率をかけ、
  ならなければ変換しない (終了コード 3)。行ごとの倍率は別、目的関数の倍率は対応.json の obj_scale に残す。
- 対応.json: 元の目的 = obj_sign × ((OPB の目的値) / obj_scale + min_offset)。
  各元の列の値の戻し方 (cols: [l, [OPB の変数番号...]]) も残す。
"""
import json, math, sys
import numpy as np
import highspy

MAXD = 9


def scale_of(vals):
    """vals を整数にする最小の 10^d (d ≤ MAXD)。なければ None"""
    vals = [v for v in vals if v != 0.0]
    for d in range(MAXD + 1):
        s = 10.0 ** d
        if all(abs(v * s - round(v * s)) <= 1e-9 * max(1.0, abs(v * s)) for v in vals):
            return s
    return None


def main(mps, out, mapf):
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    if h.readModel(mps) != highspy.HighsStatus.kOk:
        print("read error", file=sys.stderr); sys.exit(5)
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    integ = [int(t) for t in lp.integrality_] if len(lp.integrality_) else [0] * n
    cl, cu = list(lp.col_lower_), list(lp.col_upper_)
    INF = 1e20
    # 列を 0-1 の変数に写す
    nv = 0
    cols = []  # 列 j: (l, [(変数番号, 重み)])
    extra = []  # 2 進の上限の行: ([(v, w)], 上限)
    for j in range(n):
        if integ[j] == 0:
            print(f"continuous column {j}", file=sys.stderr); sys.exit(2)
        l, u = math.ceil(cl[j] - 1e-9), math.floor(cu[j] + 1e-9)
        if cl[j] <= -INF or cu[j] >= INF:
            print(f"unbounded integer column {j}", file=sys.stderr); sys.exit(2)
        w = u - l
        if w < 0:
            print(f"empty domain {j}", file=sys.stderr); sys.exit(2)
        if w == 0:
            cols.append((l, [])); continue
        K = max(1, int(w).bit_length())
        if K > 20:
            print(f"wide integer column {j} ({w})", file=sys.stderr); sys.exit(2)
        vs = []
        for k in range(K):
            nv += 1; vs.append((nv, 1 << k))
        cols.append((l, vs))
        if (1 << K) - 1 > w:
            extra.append((vs, w))
    # 行
    A = lp.a_matrix_
    st, ix, va = list(A.start_), list(A.index_), list(A.value_)
    rows = [[] for _ in range(m)]
    for j in range(n):
        for p in range(st[j], st[j + 1]):
            rows[ix[p]].append((j, va[p]))
    lines = []
    def lin(terms):
        # terms: 列 → 係数。0-1 の変数の項と定数に展開する
        d = {}; c0 = 0.0
        for j, a in terms:
            l, vs = cols[j]
            c0 += a * l
            for v, w in vs:
                d[v] = d.get(v, 0.0) + a * w
        return d, c0
    for i in range(m):
        d, c0 = lin(rows[i])
        lo, up = lp.row_lower_[i], lp.row_upper_[i]
        for sense, rhs in ((">=", lo), ("<=", up)) if lo != up else (("=", lo),):
            if abs(rhs) >= INF:
                continue
            r = rhs - c0
            s = scale_of(list(d.values()) + [r])
            if s is None:
                print(f"non-integral row {i}", file=sys.stderr); sys.exit(3)
            coef = {v: int(round(a * s)) for v, a in d.items() if round(a * s) != 0}
            rr = int(round(r * s))
            if sense == "<=":
                coef = {v: -a for v, a in coef.items()}; rr = -rr; sense = ">="
            if not coef:
                if (sense == ">=" and 0 < rr) or (sense == "=" and rr != 0):
                    print(f"infeasible empty row {i}", file=sys.stderr); sys.exit(4)
                continue
            lines.append(" ".join(f"{a:+d} x{v}" for v, a in coef.items()) + f" {sense} {rr} ;")
    for vs, w in extra:
        lines.append(" ".join(f"{-wt:+d} x{v}" for v, wt in vs) + f" >= {-w} ;")
    # 目的関数 (最小化に直す)
    sign = -1.0 if lp.sense_ == highspy.ObjSense.kMaximize else 1.0
    d, c0 = lin([(j, sign * c) for j, c in enumerate(lp.col_cost_) if c != 0.0])
    s = scale_of(list(d.values()))
    if s is None:
        print("non-integral objective", file=sys.stderr); sys.exit(3)
    obj = {v: int(round(a * s)) for v, a in d.items() if round(a * s) != 0}
    with open(out, "w") as f:
        f.write(f"* #variable= {nv} #constraint= {len(lines)}\n")
        if obj:
            f.write("min: " + " ".join(f"{a:+d} x{v}" for v, a in obj.items()) + " ;\n")
        else:
            f.write("min: +0 x1 ;\n")
        f.write("\n".join(lines) + "\n")
    # NuPBO などの wecnf の o の値 → OPB の目的値: 負の係数の和を足す (正の係数 c x は x=1 で c、負は x=0 で −c の重みの soft 節)
    neg = sum(a for a in obj.values() if a < 0)
    json.dump({"obj_scale": s, "min_offset": c0 + sign * lp.offset_, "obj_sign": sign, "neg_sum": neg, "nvars": nv,
               "ncons": len(lines), "n": n, "cols": [[l, [[v, w] for v, w in vs]] for l, vs in cols]}, open(mapf, "w"))
    print(f"ok vars {nv} cons {len(lines)} obj_scale {s}")


if __name__ == "__main__":
    main(*sys.argv[1:4])

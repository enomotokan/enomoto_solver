"""目的が連続列だけの MIP (終わりの時刻の最大を小さくする割り当てと順序) の乱数生成で、MIP の結果を HiGHS と比べる
(`ENOMOTO_MIP_LCGBANK_Q0` の検査用: p0 = 0 の問題に渡す最初の LCG。2026-12-30)。

使い方: python3 scripts/mip_fuzz_minmax.py 件数 [開始シード]
仕事を機械に割り当て (0-1)、機械ごとの仕事の合計 <= C。一部の仕事の組は順序つき (big-M)、一部は同じ機械に置けない・期限がある (実行不能もある)。
"""
import random, sys
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H))
# HiGHS と当方で解く関数 (highs・ours) を借りる (読み込むと走り出す台本なので、くり返しの前までを実行する)
F = {"__name__": "f", "__file__": str(H / "mip_fuzz_fixed_charge.py")}; exec((H / "mip_fuzz_fixed_charge.py").read_text().split("\nN = int(")[0], F)

inf = float("inf")


def gen(seed):
    g = random.Random(seed); nj, nm = g.randint(4, 11), g.randint(2, 4); d = [g.randint(1, 30) / g.choice((1, 1, 2, 10)) for _ in range(nj)]
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []

    def var(l, u, cost, i):
        lo.append(l); up.append(u); c.append(cost); it.append(i); return len(lo) - 1

    def row(r, l, u):
        rows.append(r); rlo.append(l); rup.append(u)
    M = sum(d) + 50.0; z = var(0.0, inf, 1.0, False); x = [[var(0.0, 1.0, 0.0, True) for _ in range(nm)] for _ in range(nj)]
    s = [var(0.0, M, g.choice((0.0, 0.0, 0.1)), False) for _ in range(nj)] if g.random() < 0.6 else None
    for j in range(nj):
        row([(a, 1.0) for a in x[j]], 1.0, 1.0)
        if s: row([(z, 1.0), (s[j], -1.0)], d[j], inf)
    for m in range(nm): row([(z, 1.0)] + [(x[j][m], -d[j]) for j in range(nj)], 0.0, inf)
    for i in range(nj):
        for j in range(i):
            if s and g.random() < 0.35:   # 順序: i が先か j が先
                y = var(0.0, 1.0, 0.0, True); row([(s[i], 1.0), (s[j], -1.0), (y, M)], d[j], inf); row([(s[j], 1.0), (s[i], -1.0), (y, -M)], d[i] - M, inf)
            if g.random() < 0.12:
                for m in range(nm): row([(x[i][m], 1.0), (x[j][m], 1.0)], -inf, 1.0)
    if g.random() < 0.15: up[z] = max(d) + g.random() * sum(d) / nm
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    n, s0 = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0; inf_n = 0
    for k in range(s0, s0 + n):
        lp = gen(k); a, b = F["highs"](lp), F["ours"](lp); o = a[0] == "Optimal", b[0] == "optimal"; inf_n += not o[0]
        if o[0] != o[1] or (o[0] and abs(a[1] - b[1]) > 1e-5 * max(1.0, abs(a[1]))): bad += 1; print("NG", k, a, b, flush=True)
    print(f"{n} 問、食い違い {bad}、実行不能 {inf_n}")

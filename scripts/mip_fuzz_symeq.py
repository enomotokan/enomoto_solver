"""従属な等式と対称性の両方をもつ乱数の割り当て問題で、HiGHS と最適値を突き合わせる
(python scripts/mip_fuzz_symeq.py 問題数 [開始seed] [大きさの倍率])。analysis/domcutfix_20261223 で足した。

G_row の検出の後に、オービトープの固定で冗長になった行 (`orbpp_reprobe`) と従属な等式 (`DEPDROP=sa`) の両方が外れる問題を作り、
支配のカットの行の突き合わせ (`ENOMOTO_MIP_DOMROWMAP`、既定で入) を通す:
- 仕事 i をちょうど 1 台の機械 m に置く (Σ_m x_im = 1) + 機械ごとの仕事の数が決まっている (Σ_i x_im = k_m、Σ k_m = 仕事の数) → 等式が 1 本従属。
  確率 1/3 で機械の組ごとの数の行 (和の等式) も足し、従属な等式を増やす。
- 機械ごとの容量の行 (重さは同じか 1 台だけ違う)、確率 1/2 で同じ機械に置けない組 (オービトープの固定で冗長になりやすい行)。
- 目的: 仕事ごと・機械の組ごとの費用。組の中の機械は同じ費用 (目的も保つ群)、組どうしは費用だけが違う (行だけの群 G_row がより大きい)。
  確率 1/3 で同じ重さ・費用の仕事を混ぜる。右辺をずらした実行不能な問題も少し混ぜる。
環境変数は mip_fuzz_symmetric.py と同じ (FUZZ_TL)。"""
import os, random, sys
inf = float('inf')
SCALE = int(sys.argv[3]) if len(sys.argv) > 3 else 1


def gen(seed):
    g = random.Random(seed)
    nm = g.randint(3, 5) + SCALE - 1
    ni = g.randint(nm, 3 * nm) * SCALE
    ng = g.randint(1, 2); grp = sorted(g.randrange(ng) for _ in range(nm))
    hard = g.random() < 0.7  # 重さを大きく容量をきつくして、木の探索まで届かせる
    w = [g.randint(20, 99) if hard else g.randint(2, 9) for _ in range(ni)]
    c0 = [[g.randint(1, 12) for _ in range(ng)] for _ in range(ni)]
    if g.random() < 1 / 3:
        for i in range(1, ni):
            if g.random() < 0.4: w[i], c0[i] = w[i - 1], c0[i - 1]
    k = [ni // nm] * nm
    for m in range(ni % nm): k[m] += 1
    avg = sum(w) / nm
    cap = [max(max(w), int(avg * (g.uniform(1.01, 1.1) if hard else g.uniform(1.05, 1.5))) + 1)] * nm
    if g.random() < 0.15: cap[g.randrange(nm)] += g.randint(1, 5)
    x = {(i, m): i * nm + m for i in range(ni) for m in range(nm)}
    n = ni * nm
    c = [float(c0[i][grp[m]]) for i in range(ni) for m in range(nm)]
    rows, rlo, rup = [], [], []
    def add(r, l, u): rows.append(r); rlo.append(l); rup.append(u)
    for i in range(ni): add([(x[i, m], 1.0) for m in range(nm)], 1.0, 1.0)
    shift = 1.0 if g.random() < 0.03 else 0.0
    for m in range(nm): add([(x[i, m], 1.0) for i in range(ni)], k[m] + shift * (m == 0), k[m] + shift * (m == 0))
    if g.random() < 1 / 3:
        a = g.randint(1, nm - 1)
        add([(x[i, m], 1.0) for i in range(ni) for m in range(a)], float(sum(k[:a])) + shift, float(sum(k[:a])) + shift)
    for m in range(nm): add([(x[i, m], float(w[i])) for i in range(ni)], -inf, float(cap[m]))
    if g.random() < 0.5:
        for _ in range(g.randint(1, ni if not hard else ni // 2)):
            a, b = g.sample(range(ni), 2)
            for m in range(nm): add([(x[a, m], 1.0), (x[b, m], 1.0)], -inf, 1.0)
    return [0.0] * n, [1.0] * n, c, [True] * n, rows, rlo, rup


# 解いて突き合わせる所は mip_fuzz_symmetric.py と同じ (問題を作る関数だけを入れ替える)
if __name__ == "__main__":
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mip_fuzz_symmetric.py")).read()
    i = src.index("def gen(seed):"); j = src.index("# HiGHS と自分のソルバーで解く")
    ns = {"__name__": "__main__", "__file__": os.path.abspath(__file__)}
    exec(compile(src[:i] + "gen = None\n" + src[j:].replace("lp = gen(seed)", "lp = GEN(seed)"), "mip_fuzz_symmetric.py", "exec"), dict(ns, GEN=gen))

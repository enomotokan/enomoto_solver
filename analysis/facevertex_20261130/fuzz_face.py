"""試作 ENOMOTO_MIP_FACE_VERTEX の誤答の確かめ用の fuzz: 最適面の広い (双対退化した) 小さな MIP を作り、HiGHS と最適値を突き合わせる。
既定の 7 本の fuzz の問題では、最適面の中で端数の列が減る頂点がほとんど無く、試作が頂点を採る道を通らなかった (300 問で 0 回)。
ここでは、費用が 1〜3 の小さな整数の被覆・詰め込み・割り当ての形 (同じ目的値の頂点が多い) に、一般整数と連続の列を少し混ぜる。
使い方: python fuzz_face.py 問題数 [開始seed]  (ENOMOTO_MIP_LOG=1 なら stderr に FACE_VERTEX の行が出る)"""
import random, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
src = open(R / "scripts/mip_fuzz_vs_highs.py").read().split("N=int(sys.argv[1])")[0]
ns = {}; exec(compile(src, str(R / "scripts/mip_fuzz_vs_highs.py"), "exec"), ns)
highs, ours = ns["highs"], ns["ours"]
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    kind = g.choice(["cover", "pack", "assign", "mixed"])
    n = g.randint(15, 60)
    lo = [0.0] * n; up = [1.0] * n; it = [True] * n
    c = [float(g.randint(1, 3)) for _ in range(n)]
    rows = []; rlo = []; rup = []
    if kind == "assign":
        k = max(2, int(n ** 0.5)); n = k * k
        lo = [0.0] * n; up = [1.0] * n; it = [True] * n; c = [float(g.randint(1, 2)) for _ in range(n)]
        for i in range(k):
            rows.append([(i * k + j, 1.0) for j in range(k)]); rlo.append(1.0); rup.append(1.0)
            rows.append([(j * k + i, 1.0) for j in range(k)]); rlo.append(1.0); rup.append(1.0)
        # 奇数の和の制約で整数性を崩す
        for _ in range(g.randint(1, 3)):
            s = g.sample(range(n), g.randint(3, min(7, n)))
            rows.append([(j, 1.0) for j in s]); rlo.append(-inf); rup.append(float(len(s) // 2))
        return lo, up, c, it, rows, rlo, rup
    for _ in range(g.randint(n // 3, n)):
        s = g.sample(range(n), g.randint(2, min(6, n)))
        if kind == "cover" or (kind == "mixed" and g.random() < 0.5):
            rows.append([(j, 1.0) for j in s]); rlo.append(1.0); rup.append(inf)
        else:
            rows.append([(j, 1.0) for j in s]); rlo.append(-inf); rup.append(1.0)
    if kind in ("pack",):
        c = [-v for v in c]
    if kind == "mixed":
        for j in range(n):
            r = g.random()
            if r < 0.15:
                up[j] = float(g.randint(2, 5))
            elif r < 0.25:
                it[j] = False; up[j] = float(g.randint(1, 4))
        if g.random() < 0.5:
            c = [-v if g.random() < 0.3 else v for v in c]
    return lo, up, c, it, rows, rlo, rup


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    a = highs(lp); b = ours(lp)
    ok = a[0].lower() == b[0].lower() and (a[1] is None or b[1] is None or abs(a[1] - b[1]) <= 1e-6 * max(1.0, abs(a[1])))
    if not ok:
        bad += 1
        print("BAD", seed, a, b[:2], flush=True)
print(f"bad {bad} of {N} time {time.time() - t0:.1f}")

"""固定列を混ぜた DWBOUND の fuzz: analysis/dwagg_20261225/fuzz_dw.py の問題に、下限 = 上限の列を前・途中へ差し込んで番号をずらし (行にも費用にも入れ、右辺をその分だけ
動かす)、FINALDROP が落とした後の番号で列生成が正しく動くかを HiGHS の答えと比べて見る。python3 fuzz_dwfix.py 件数 [開始シード] (環境変数は fuzz_dw.py と同じ)。"""
import pathlib
s = (pathlib.Path(__file__).resolve().parents[1] / "dwagg_20261225/fuzz_dw.py").read_text().replace("pathlib.Path(__file__).resolve().parents[2]", f"pathlib.Path({str(pathlib.Path(__file__).resolve().parents[2])!r})")
i = s.index("\nN = int(sys.argv[1])"); exec(s[:i]); gen0 = gen


def gen(seed):
    lo, up, c, it, rows, rl, ru = gen0(seed); g = random.Random(seed * 7 + 1); n = len(lo); mp = []; L, U, C, I, F = [], [], [], [], []
    for j in range(n + 1):
        while g.random() < (0.7 if j == 0 else 0.25):
            v = float(g.choice([0, 1, 1, 2, 3])) if g.random() < 0.7 else g.choice([0.5, 1.25, -2.0, 0.1]); F.append(len(L)); L.append(v); U.append(v); C.append(float(g.randint(-9, 9))); I.append(v == int(v) and g.random() < 0.7)
        if j < n: mp.append(len(L)); L.append(lo[j]); U.append(up[j]); C.append(c[j]); I.append(it[j])
    R, RL, RU = [], [], []
    for r, a, b in zip(rows, rl, ru):
        q = [(mp[j], x) for j, x in r]; k = 0.0
        for f in F:
            if g.random() < 0.3: x = float(g.choice([-4, -2, 1, 2, 4])); q.append((f, x)); k += x * L[f]
        R.append(sorted(q)); RL.append(a + k); RU.append(b + k)
    return L, U, C, I, R, RL, RU


exec(s[i:])

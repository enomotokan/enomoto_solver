"""乱数の箱詰め 30 問 (MPS)。python3 gen.py 置き場。品目 40〜200、容量 100〜1000、箱の数は FFD の数 (上限として置く)、費用はみな 1。
大きさの範囲は 4 つ: 容量の 20〜65% (supportcase18 と同じ型)・10〜50%・5〜35%・25〜50% (3 つ組に近い)。種は問題の番号"""
import random, sys
from pathlib import Path
D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True)
R = [(.2, .65), (.1, .5), (.05, .35), (.25, .5)]
for q in range(30):
    g = random.Random(1000 + q); n = [40, 60, 80, 120, 200][q % 5]; cap = g.choice([100, 150, 300, 1000]); a, b = R[q % 4]
    s = [g.randint(int(a * cap), int(b * cap)) for _ in range(n)]
    load = []
    for x in sorted(s, reverse=True):
        k = next((k for k, l in enumerate(load) if l + x <= cap), None)
        if k is None: load.append(x)
        else: load[k] += x
    m = len(load); L = [f"NAME bp{q:02d}", "ROWS", " N obj"] + [f" E i{i}" for i in range(n)] + [f" L b{k}" for k in range(m)] + ["COLUMNS", " M1 'MARKER' 'INTORG'"]
    for k in range(m): L.append(f" y{k} obj 1 b{k} {-cap}")
    for i in range(n):
        for k in range(m): L.append(f" x{i}_{k} i{i} 1 b{k} {s[i]}")
    L += [" M2 'MARKER' 'INTEND'", "RHS"] + [f" RHS i{i} 1" for i in range(n)] + ["BOUNDS"] + [f" BV BND y{k}" for k in range(m)] + [f" BV BND x{i}_{k}" for i in range(n) for k in range(m)] + ["ENDATA"]
    (D / f"bp{q:02d}.mps").write_text("\n".join(L) + "\n")
    print(f"bp{q:02d}", "品目", n, "容量", cap, "大きさ", (a, b), "FFD", m, "下限", -(-sum(s) // cap))

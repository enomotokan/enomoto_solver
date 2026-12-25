"""乱数の箱詰め、2 組目 30 問 (bp30〜bp59)。gen.py との違い: 容量が 1 万〜10 万で大きさがほとんど重ならない (同じ大きさの品目は前処理が整数列にまとめ、
検出から外れるため) こと、FFD の数が下限より多い問題だけを種の順に取ること (試した数も出す)。以下は gen.py と同じ:
乱数の箱詰め (MPS)。python3 gen.py 置き場。品目 40〜200、容量 100〜1000、箱の数は FFD の数 (上限として置く)、費用はみな 1。
大きさの範囲は 4 つ: 容量の 20〜65% (supportcase18 と同じ型)・10〜50%・5〜35%・25〜50% (3 つ組に近い)。種は問題の番号"""
import random, sys
from pathlib import Path
D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True)
R = [(.2, .65), (.1, .5), (.05, .35), (.25, .5)]
q = 29; seed = 2000
while q < 59:
    seed += 1; g = random.Random(seed); n = [40, 60, 80, 120, 200][seed % 5]; cap = g.choice([10000, 30000, 100000]); a, b = R[seed % 4]
    s = [g.randint(int(a * cap), int(b * cap)) for _ in range(n)]
    load = []
    for x in sorted(s, reverse=True):
        k = next((k for k, l in enumerate(load) if l + x <= cap), None)
        if k is None: load.append(x)
        else: load[k] += x
    if len(load) <= -(-sum(s) // cap): continue
    q += 1; m = len(load); L = [f"NAME bp{q:02d}", "ROWS", " N obj"] + [f" E i{i}" for i in range(n)] + [f" L b{k}" for k in range(m)] + ["COLUMNS", " M1 'MARKER' 'INTORG'"]
    for k in range(m): L.append(f" y{k} obj 1 b{k} {-cap}")
    for i in range(n):
        for k in range(m): L.append(f" x{i}_{k} i{i} 1 b{k} {s[i]}")
    L += [" M2 'MARKER' 'INTEND'", "RHS"] + [f" RHS i{i} 1" for i in range(n)] + ["BOUNDS"] + [f" BV BND y{k}" for k in range(m)] + [f" BV BND x{i}_{k}" for i in range(n) for k in range(m)] + ["ENDATA"]
    (D / f"bp{q:02d}.mps").write_text("\n".join(L) + "\n")
    print(f"bp{q:02d}", "品目", n, "容量", cap, "大きさ", (a, b), "FFD", m, "下限", -(-sum(s) // cap))
print("試した種", seed - 2000)

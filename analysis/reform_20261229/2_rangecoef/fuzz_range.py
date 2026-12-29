"""範囲の行 (係数 1〜1e7、整数) を持つ小さい純整数の問題を全列挙と比べる: python fuzz_range.py 件数 種 置き場 [スレッド]。係数も辺も整数なので正しい値は誤差なし。
z_U・z_L が違う行 (分ける形で係数が 2 通りになる行) を必ず含むように、辺を活動量の端の近くに置く"""
import itertools, os, random, sys, time
from pathlib import Path
import numpy as np
from enomoto_solver import benchmark_highs as bh
N, seed, W, T = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1; bad = inf = tight = 0; t0 = time.time()
for s in range(seed, seed + N):
    g = random.Random(s); n = g.randint(4, 9); ub = [g.choice([1, 1, 1, 1, 2]) for _ in range(n)]; rows = []; f = f"{W}/fr_{seed}_{os.getpid()}.mps"
    for _ in range(g.randint(2, 5)):
        K = g.choice([10, 1000, 10**5, 10**7]); a = [g.choice([-1, 1, 1]) * (g.randint(1, 9) if g.random() < 0.6 else g.randint(1, K)) if g.random() < 0.8 else 0 for _ in range(n)]
        if sum(x != 0 for x in a) < 2: continue
        M, m = sum(max(x, 0) * u for x, u in zip(a, ub)), sum(min(x, 0) * u for x, u in zip(a, ub)); L, U = m + g.randint(1, 12), M - g.randint(1, 12)
        if g.random() < 0.3: U = min(U, L + g.randint(1, 40))
        if L < U: rows.append((a, L, U)); d = sorted(abs(x) for x in a if x); tight += d[-1] > min(M - U, L - m)
    c = [g.randint(-20, 20) for _ in range(n)]
    X = np.array(list(itertools.product(*[range(u + 1) for u in ub])), dtype=np.int64); ok = np.ones(len(X), bool)
    for a, L, U in rows: v = X @ np.array(a); ok &= (L <= v) & (v <= U)
    best = int((X[ok] @ np.array(c)).min()) if ok.any() else None; inf += best is None
    q = "NAME F\nROWS\n N OBJ\n" + "".join(f" L R{i}\n" for i in range(len(rows))) + "COLUMNS\n    M1 'MARKER' 'INTORG'\n" + "".join(f"    X{j} OBJ {c[j]}\n" + "".join(f"    X{j} R{i} {r[0][j]}\n" for i, r in enumerate(rows) if r[0][j]) for j in range(n)) + "    M2 'MARKER' 'INTEND'\nRHS\n" + "".join(f"    RHS R{i} {r[2]}\n" for i, r in enumerate(rows)) + "RANGES\n" + "".join(f"    RNG R{i} {r[2] - r[1]}\n" for i, r in enumerate(rows)) + "BOUNDS\n" + "".join(f" UP BND X{j} {u}\n" for j, u in enumerate(ub)) + "ENDATA\n"
    open(f, "w").write(q); t1 = time.time(); m = bh._read_our_model(Path(f))[0]; r = m.solve(None, False, 30.0, 1e-9, None, T); z = r["objective"] if r["status"] == "optimal" else None
    if time.time() - t1 > 2: print("遅い", s, r["status"], round(time.time() - t1, 1), "秒", flush=True)
    if (best is None) != (z is None) or (best is not None and abs(best - z) > 1e-6): bad += 1; print("bad", s, best, r["status"], z, flush=True)
print(f"{N} 件 (種 {seed}〜、{T} スレッド): 締めの当てはまる範囲の行 {tight}、解なし {inf}、誤り {bad}、{time.time() - t0:.0f} 秒")

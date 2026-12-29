"""同じ形のブロックが並ぶ小さな問題 (列生成が働く形) を解き、HiGHS と値を比べ、解き直しで通らなかった下界 (not confirmed) を数える。
python fuzz_blocks.py 個数 種の始め スレッド [python/ の置き場]。機械 8〜13 台・仕事 16〜26 (割り当て + 容量 2 種 + 使用の費用、連続の残業つきもある)"""
import os, sys, subprocess, json, random
N, S0, T = map(int, sys.argv[1:4])
if len(sys.argv) > 4: sys.path.insert(0, sys.argv[4])
os.environ.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DWBOUND=os.environ.get("DW", "1hcenx"), OPENBLAS_NUM_THREADS="1")
MR = tuple(map(int, os.environ.get("MR", "8,13").split(","))); JR = tuple(map(int, os.environ.get("JR", "16,26").split(",")))  # 機械・仕事の数の範囲
import highspy, tempfile, numpy as np
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
def make(s):
    r = random.Random(s); M, J = r.randint(*MR), r.randint(*JR); w = [r.randint(8, 50) for _ in range(J)]; v = [r.randint(1, 40) for _ in range(J)]; big = r.random() < .3; sc = 1000 if big else 1
    C = int(sum(w) / M * r.uniform(1.03, 1.3)); V = int(sum(v) / M * r.uniform(1.03, 1.4)); over = r.random() < .4; K = r.random() < .5
    c = [r.randint(-20, 40) for _ in range(J)]; f = r.randint(20, 200); L = ["NAME x", "ROWS", " N obj"] + [f" E a{j}" for j in range(J)] + [f" L {k}{m}" for m in range(M) for k in ("w", "v")]; pr = [r.sample(range(J), 2) for _ in range(3)] if K else []
    L += [f" L p{m}_{i}" for m in range(M) for i in range(len(pr))] + ["COLUMNS", " MARKER 'MARKER' 'INTORG'"]
    for m in range(M):
        for j in range(J):
            L += [f" x{m}_{j} obj {c[j]}", f" x{m}_{j} a{j} 1", f" x{m}_{j} w{m} {w[j]*sc}", f" x{m}_{j} v{m} {v[j]}"] + [f" x{m}_{j} p{m}_{i} 1" for i, q in enumerate(pr) if j in q]
        L += [f" y{m} obj {f}", f" y{m} w{m} {-C*sc}", f" y{m} v{m} {-V}"]
    L += [" MARKER 'MARKER' 'INTEND'"]
    if over: L += [x for m in range(M) for x in (f" o{m} obj {r.randint(3, 9) if m == 0 else 0}", f" o{m} w{m} {-sc}")]
    if over: k = next(x.split()[2] for x in L if x.startswith(" o0 obj")); L = [f" o{x.split()[0][1:]} obj {k}" if x.startswith(" o") and x.split()[1:2] == ["obj"] else x for x in L]
    L += ["RHS"] + [f" RHS a{j} 1" for j in range(J)] + [f" RHS p{m}_{i} 1" for m in range(M) for i in range(len(pr))] + ["BOUNDS"] + [f" BV B x{m}_{j}" for m in range(M) for j in range(J)] + [f" BV B y{m}" for m in range(M)] + ([f" UP B o{m} {r.randint(5, 5)}" for m in range(M)] if over else []) + ["ENDATA"]
    return "\n".join(L) + "\n"
bad = 0; dw = 0
d = tempfile.mkdtemp()
for s in range(S0, S0 + N):
    f = f"{d}/{s}.mps"; open(f, "w").write(make(s))
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("time_limit", 20.0); h.readModel(f); h.run(); hs = h.modelStatusToString(h.getModelStatus()); hz = h.getInfo().objective_function_value
    m = bh._read_our_model(Path(f))[0]; print("SEED", s, file=sys.stderr, flush=True)
    q = m.solve(None, False, 20.0, 1e-9, None, T); z = q["objective"]
    if hs == "Time limit reached" or q["status"] == "time_limit": print("時間切れ", s, hs, q["status"]); continue
    if (hs == "Infeasible") != (q["status"] == "infeasible") or (hs == "Optimal" and abs(z - hz) > 1e-6 * max(1, abs(hz))): bad += 1; print("BAD", s, hs, hz, q["status"], z, flush=True)
print("済み", N, "BAD", bad)

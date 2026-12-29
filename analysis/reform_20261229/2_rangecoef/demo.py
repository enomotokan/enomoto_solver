"""2 節の確かめ: 範囲の行を持つ小さい問題を本体の前処理にかけ、範囲の行が 2 本に分かれて締まることを見る。python demo.py 置き場 (PYTHONPATH=python)
行 0: 3 ≤ 20 b + Σ_{1..8} w_k y_k ≤ 26 (y は 0〜1 の連続、Σ w = 14)。z_U = 34 − 26 = 8、z_L = 3 − 0 = 3。1 本の形は 8、分ける形は上側 8・下側 3"""
import os, subprocess, sys
from rc import *
f, w = sys.argv[1] + "/demo.mps", [1, 1, 1, 2, 2, 2, 2, 3]; q = sys.argv[1] + "/demo_pre.mps"
s = "NAME demo\nROWS\n N OBJ\n L R0\n L R1\n L R2\nCOLUMNS\n    M1 'MARKER' 'INTORG'\n    B OBJ 3.1 R0 20\n    B2 OBJ 2.3 R1 1\n    M2 'MARKER' 'INTEND'\n".replace("OBJ 3.1 R0 20", "OBJ 3.1\n    B R0 20\n    B R2 1").replace("OBJ 2.3 R1 1", "OBJ 2.3\n    B2 R1 -3\n    B2 R2 1")
for k, x in enumerate(w): s += f"    Y{k} OBJ {[1.7, -0.9, 1.3, -1.1, 0.7, -0.6, 1.9, -0.4][k]}\n    Y{k} R0 {x}\n    Y{k} R1 {[1, 2, 1, 3, 1, 1, 2, 1][k]}\n"
s += "RHS\n    RHS R0 26\n    RHS R1 4\n    RHS R2 1\nRANGES\n    RNG R0 23\nBOUNDS\n UP BND B 1\n UP BND B2 1\n" + "".join(f" UP BND Y{k} 1\n" for k in range(8)) + "ENDATA\n"; open(f, "w").write(s)
e = dict(os.environ, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=q[:-4], ENOMOTO_MIP_LOG="1"); W = os.path.dirname(os.path.abspath(__file__)) + "/../../rel240g_20261228/worker.py"
r = subprocess.run([sys.executable, W, "ours", f, "20", "1", "1e-9"], env=e, capture_output=True, text=True); print(*[l for l in r.stderr.splitlines() if "tightened" in l or "merged" in l or "dumped" in l][:6], r.stdout.strip() or r.stderr[-400:], sep="\n")
for n in ("0",):
    a = arrays(load(q[:-4] + f"_{n}.mps"))
    for i, (c, v) in enumerate(rows_of(a)): print(a["rl"][i], "≤", " ".join(f"{x:+g}·{a['cn'][j]}" for j, x in zip(c, v)), "≤", a["ru"][i])

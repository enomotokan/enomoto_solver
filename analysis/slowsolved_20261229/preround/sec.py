"""前処理だけの秒を 2 つの版で交互に測る (直列、1 本ずつ)。python3 sec.py <基準> <新> <出力 jsonl> <回数> <問題 ...>
根の前で止めた走の PRETIME total と、run_extended の呼びの秒の合計を控える。指紋の計算の分は両版に同じだけ入る。"""
import json, os, re, subprocess, sys
from pathlib import Path
M = Path(__file__).resolve().parents[3]
B, N, OUT, K, P = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5:]
CODE = "import sys; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; bh._read_our_model(Path(sys.argv[1]))[0].solve(None, False, 600.0, 1e-4, None, 1)"
for k in range(K):
    for p in P:
        for arm, V in (("b", B), ("n", N)) if k % 2 == 0 else (("n", N), ("b", B)):
            env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V + "/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_DEBUG_PRESOLVE_ROUNDS="1")
            e = subprocess.run([sys.executable, "-c", CODE, str(M / f".miplib_cache/{p}.mps")], env=env, capture_output=True, text=True, errors="replace", cwd="/").stderr
            t = re.search(r"^PRETIME total=([\d.]+)", e, re.M)
            r = dict(p=p, k=k, arm=arm, total=float(t[1]) if t else None, red=round(sum(float(x) for x in re.findall(r"PRESOLVE_ROUNDS_END.* t=([\d.]+)ms", e)) / 1e3, 3))
            open(OUT, "a").write(json.dumps(r) + "\n"); print(r, flush=True)

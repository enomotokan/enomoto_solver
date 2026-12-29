"""頼みの 3: 鎖の直しの前後 (b7255a6011 と 6485a79be6) を、LCG の線形の解析の重い数問で、1T・種 1・ノードの上限で交互に解く。
python3 ab3.py 出力.jsonl ノード上限 回数 [cachegrind] 札=python置き場[@環境変数=値] 札=...   続きから回る。cachegrind なら命令数も取る (1 回)。
問題は環境変数 AB3_PROBS (, 区切り) で替えられる。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
OUT, NL, REP = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]); CG = sys.argv[4] == "cachegrind"; ARMS = [a.split("=", 1) for a in sys.argv[5 if CG else 4:]]
MAIN = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = os.environ.get("AB3_PROBS", "cvs16r128-89,ns1116954,mzzv42z,neos-860300").split(",")
done = {(r["arm"], r["problem"], r["rep"], r["cg"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, 3600.0, None, None, 1); print({k: v for k, v in r.items() if isinstance(v, (int, float, str))})")
for rep in range(REP):
    for p in PROBS:
        for arm, spec in (ARMS if rep % 2 == 0 else ARMS[::-1]):
            py, *kv = spec.split("@")
            if (arm, p, rep, CG) in done: continue
            f = rb.fetch(p, MAIN / ".miplib_cache")
            env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=NL, PYTHONHASHSEED="0")
            env.update(x.split("=", 1) for x in kv)
            cmd = [sys.executable, "-c", CODE, str(MAIN / "scripts"), str(f)]
            if CG: cmd = ["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null"] + cmd
            t0 = time.time(); pr = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd="/")
            r = next((eval(l, {"inf": float("inf"), "nan": float("nan")}) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
            ir = re.search(r"I\s+refs:\s+([\d,]+)", pr.stderr)
            rec = {"arm": arm, "problem": p, "rep": rep, "cg": CG, "secs": round(time.time() - t0, 3), "ir": int(ir[1].replace(",", "")) if ir else None,
                   **{k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations")}}
            open(OUT, "a").write(json.dumps(rec) + "\n"); print(json.dumps(rec), flush=True)

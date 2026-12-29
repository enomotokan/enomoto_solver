"""数問を種ごとに 2 腕で交互に解く: python3 few.py 出力.jsonl スレッド 秒 問題,... 種,... 札=python置き場[@環境変数=値[@...]] ...
各走は別プロセス (ENOMOTO_ の環境変数は札の分だけ)。続きから回る。"""
import json, os, subprocess, sys, time
from pathlib import Path
OUT, TH, TL = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; PROBS = sys.argv[4].split(","); SEEDS = sys.argv[5].split(","); ARMS = [a.split("=", 1) for a in sys.argv[6:]]
MAIN = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
done = {(r["arm"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, float(sys.argv[3]), None, None, int(sys.argv[4])); print({k: v for k, v in r.items() if isinstance(v, (int, float, str))})")
k = 0
for p in PROBS:
    f = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache")
    for s in SEEDS:
        k += 1
        for arm, spec in (ARMS if k % 2 else ARMS[::-1]):
            if (arm, f.stem, s) in done: continue
            py, *kv = spec.split("@")
            env = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_T_MIP_SEED=s); env.update(x.split("=", 1) for x in kv)
            t0 = time.time()
            pr = subprocess.run([sys.executable, "-c", CODE, str(MAIN / "scripts"), str(f), TL, TH], env=env, capture_output=True, text=True, cwd="/")
            r = next((eval(l, {"inf": float("inf"), "nan": float("nan")}) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
            rec = {"arm": arm, "problem": f.stem, "seed": s, "th": TH, "secs": round(time.time() - t0, 2), **{x: r.get(x) for x in ("status", "objective", "best_bound", "nodes", "lp_iterations")}}
            open(OUT, "a").write(json.dumps(rec) + "\n"); print(json.dumps(rec), flush=True)

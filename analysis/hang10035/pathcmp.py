"""期限を線形の学びに見せる直し (頼みの 1) の道筋の確かめ: P58 の各問題を 1T・種 1・ノードの上限・時間の上限で、2 つの版で 1 本ずつ解き、
状態・目的値・ノード数・LP の反復を比べる。python3 pathcmp.py 出力.jsonl ノード上限 秒 札=python置き場[@環境変数=値] [...]  続きから回る。"""
import json, os, subprocess, sys, time
from pathlib import Path
OUT, NL, TL = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; ARMS = [a.split("=", 1) for a in sys.argv[4:]]
MAIN = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
probs = []
for p, s, *_ in json.load(open(MAIN / "analysis/core2p58_20261229/jobs_x1.json")):
    if s == "ours" and Path(p).stem not in probs: probs.append(Path(p).stem)
done = {(r["arm"], r["problem"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, float(sys.argv[3]), None, None, 1); print({k: v for k, v in r.items() if isinstance(v, (int, float, str))})")
for p in probs:
    for arm, spec in ARMS:
        py, *kv = spec.split("@")
        if (arm, p) in done: continue
        f = rb.fetch(p, MAIN / ".miplib_cache")
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=NL)
        env.update(x.split("=", 1) for x in kv)
        t0 = time.time()
        pr = subprocess.run([sys.executable, "-c", CODE, str(MAIN / "scripts"), str(f), TL], env=env, capture_output=True, text=True, cwd="/")
        r = next((eval(l, {"inf": float("inf"), "nan": float("nan")}) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
        rec = {"arm": arm, "problem": p, "secs": round(time.time() - t0, 2), **{k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations")}}
        open(OUT, "a").write(json.dumps(rec) + "\n"); print(json.dumps(rec), flush=True)

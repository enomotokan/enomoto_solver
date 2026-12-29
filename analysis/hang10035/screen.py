"""頼みの 3 の振り分け: P58 の各問題を 1T・種 1・短い上限で、直す前と後の版で 1 本ずつ解き、LCGTK2 の行から LCG の壁時計・
線形の解析の数 (lx の 12) の和を出す。python3 screen.py 出力.jsonl 秒 札=python置き場 [札=python置き場 ...]  続きから回る。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
OUT, TL = Path(sys.argv[1]), float(sys.argv[2]); ARMS = [a.split("=", 1) for a in sys.argv[3:]]
MAIN = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
probs = []
for p, s, *_ in json.load(open(MAIN / "analysis/core2p58_20261229/jobs_x1.json")):
    if s == "ours" and Path(p).stem not in probs: probs.append(Path(p).stem)
done = {(r["arm"], r["problem"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, float(sys.argv[3]), None, None, 1); print({k: v for k, v in r.items() if isinstance(v, (int, float, str))})")
for p in probs:
    for arm, py in ARMS:
        if (arm, p) in done: continue
        f = rb.fetch(p, MAIN / ".miplib_cache")
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LCGTK_DIAG="2")
        t0 = time.time()
        pr = subprocess.run([sys.executable, "-c", CODE, str(MAIN / "scripts"), str(f), str(TL)], env=env, capture_output=True, text=True, cwd="/")
        r = next((eval(l, {"inf": float("inf"), "nan": float("nan")}) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
        wall = lin = 0.0; n = 0
        for m in re.finditer(r"LCGTK2: .*? wall ([\d.]+) .*? lx \[([^\]]*)\]", pr.stderr):
            wall += float(m[1]); xs = [int(x) for x in m[2].split(",")]; lin += xs[12] if len(xs) > 12 else 0; n += 1
        rec = {"arm": arm, "problem": p, "secs": round(time.time() - t0, 2), "lcg_wall": round(wall, 3), "lin": lin, "calls": n,
               **{k: r.get(k) for k in ("status", "objective", "nodes", "lp_iterations")}}
        open(OUT, "a").write(json.dumps(rec) + "\n"); print(json.dumps(rec), flush=True)

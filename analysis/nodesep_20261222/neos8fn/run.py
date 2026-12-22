"""neos8 の PRBSIMPLE=fn が 1T で遅く見えた件 (HEAD5 の依頼 2026-12-22): def / fn を種 1〜3 × 3 回、交互に回してログを残す。
使い方: python3 run.py <版の作業木 (ec7f03d696)>。出力は res.jsonl、ログは logs/neos8_s<種>_r<回>_<腕>.log.gz。
- 1T、300 秒、OPENBLAS_NUM_THREADS=1、ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_DEBUG_SEPPROF=1 (run_p58.py と同じ)。計測中の印を置く。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
WT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True); OUT = D / "res.jsonl"
ARMS = {"def": {}, "fn": {"ENOMOTO_MIP_PRBSIMPLE": "fn"}}
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
assert not subprocess.run(["git", "-C", str(WT), "status", "--porcelain", "--", "src", "python"], capture_output=True, text=True).stdout.strip()
GD = [Path(subprocess.run(["git", "-C", str(x), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring" for x in (MAIN, WT)]
for m in GD: m.write_text(f"pid {os.getpid()}\nwhat nodesep neos8fn\n")
done = {(r["seed"], r["rep"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
mps = rb.fetch("neos8", MAIN / ".miplib_cache")
try:
    for rep in range(3):
        for seed in (1, 2, 3):
            for arm in (ARMS if rep % 2 == 0 else list(ARMS)[::-1]):
                if (seed, rep, arm) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_SEPPROF="1", **ARMS[arm])
                t0 = time.time()
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                                    cwd="/", env=env, capture_output=True, text=True)
                with gzip.open(LOGS / f"neos8_s{seed}_r{rep}_{arm}.log.gz", "wt") as f: f.write(pr.stderr)
                res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash"}
                row = {"seed": seed, "rep": rep, "arm": arm, "commit": commit, "result": res, "wall": time.time() - t0}
                with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
                print(seed, rep, arm, res.get("status"), round(res.get("time", 0), 2), flush=True)
finally:
    for m in GD:
        try: m.unlink()
        except OSError: pass
print("all-done")

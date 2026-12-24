"""P58 のうち当方が解けた問題を HiGHS 1.16.1 の 1T で解く (ログも残す):
python3 hs.py 当方の結果.jsonl res.jsonl ログの置き場 種 [秒 (既定 150)] [問題...]
当方の札 on (既定の設定) が 100 秒以内に解けた問題だけ (問題を並べて渡せばそれだけ)。直列。計測中の印 <git dir>/measuring を置く。続きから回る。"""
import atexit, gzip, json, os, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; A = sys.argv
src, OUT, L, S = A[1], Path(A[2]), Path(A[3]), A[4]; TL = A[5] if len(A) > 5 else "150"; L.mkdir(parents=True, exist_ok=True)
P = A[6:] or sorted({r["problem"] for r in map(json.loads, open(src)) if r["tag"] == "on" and r["result"].get("status") == "optimal" and r["result"]["time"] <= 100})
done = {(r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
M = Path(subprocess.check_output(["git", "-C", str(R), "rev-parse", "--absolute-git-dir"], text=True).strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat easyslow {OUT.name}\n")
atexit.register(lambda: M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n") and M.unlink())
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=f"random_seed={S}")
for p in P:
    if (p, int(S)) in done: continue
    t0 = time.time()
    q = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-highs", str(R / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", "1"],
                       env=env, capture_output=True, text=True, cwd="/")
    res = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "rc": q.returncode})
    with gzip.open(L / f"highs_{p}_s{S}.log.gz", "wt") as f: f.write(q.stdout + q.stderr)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": "highs", "problem": p, "seed": int(S), "threads": 1, "tl": float(TL), "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M")}) + "\n")
    print(p, res.get("status"), round(res.get("time") or -1, 2), res.get("nodes"), flush=True)
print("DONE")

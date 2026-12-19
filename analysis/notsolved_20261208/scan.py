"""MIPLIB の問題を 4T で種を振って解き、not_solved の回を数える: python scan.py 札 秒 種の始め 種の終わり 問題…
ENOMOTO_MIP_LOG=1 で解き、最適・実行不能以外 (と時間切れの手前で終わった回) のログを logs/<札>_<問題>_s<種>.log.gz に残す (コミットしない)。
結果は res_scan_<札>.jsonl に足す (途中から再開できる)。外の ENOMOTO_* はそのまま渡る。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
tag, tl, s0, s1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
probs = sys.argv[5:]
th = os.environ.get("SCAN_THREADS", "4")
OUT = D / f"res_scan_{tag}.jsonl"
(D / "logs").mkdir(exist_ok=True)
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["seed"]))
for s in range(s0, s1 + 1):
    for p in probs:
        if (p, s) in done:
            continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = dict(os.environ)
        env.update({"ENOMOTO_MIP_THREADS": th, "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1"})
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) + 300)
            res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            result = json.loads(res[-1]) if res else {"status": "crash"}
            err = pr.stderr
        except subprocess.TimeoutExpired as e:
            result = {"status": "killed"}; err = (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        result.pop("trace", None)
        warn = [l for l in err.splitlines() if "WARNING" in l or "unresolved" in l or "abnormally" in l or "no LP result" in l or "MIP_TREE_DIAG" in l or "parked thread" in l][:20]
        keep = result.get("status") not in ("optimal", "infeasible", "time_limit")
        if keep:
            with gzip.open(D / "logs" / f"{tag}_{p}_s{s}.log.gz", "wt") as f:
                f.write(err)
        env_e = {k: v for k, v in os.environ.items() if k.startswith("ENOMOTO_")}
        row = {"problem": p, "seed": s, "threads": int(th), "tl": float(tl), "wall": round(time.time() - t0, 1), "result": result, "warn": warn, "env": env_e}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, s, result.get("status"), result.get("time"), result.get("objective"), result.get("bound"), len(warn), flush=True)

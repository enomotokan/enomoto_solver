"""秒の比べ (静かな台で 1 本ずつ、腕を交互に): python3 race.py <出力.jsonl> <スレッド> <秒> <種の数> <問題,…> <腕:名前=値+…> …  再開できる。計測中の印を置く。両腕とも ENOMOTO_MIP_REORDER=0"""
import json, os, subprocess, sys, time
from pathlib import Path
W = Path(__file__).resolve().parents[2]; O, TH, T, K = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]); P = sys.argv[5].split(","); A = {(x := a.split(":", 1))[0]: dict(e.split("=", 1) for e in x[1].split("+") if e) for a in sys.argv[6:]}
done = {(r["p"], r["arm"], r["seed"], r["th"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set(); M = W / ".git/measuring"; open(M, "w").write(f"pid {os.getpid()}\nwhat genaudit race {O}\n")
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_REORDER="0")
try:
    for s in range(1, K + 1):
        for i, p in enumerate(P):
            for a in (list(A) if (s + i) % 2 else list(A)[::-1]):
                if (p, a, s, TH) in done: continue
                t0 = time.time()
                try: r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(T), "--threads", TH], env=dict(base, ENOMOTO_T_MIP_SEED=str(s), **A[a]), cwd="/", capture_output=True, text=True, timeout=T + 120); js = [l for l in r.stdout.splitlines() if l.startswith("{")]
                except subprocess.TimeoutExpired: js = []
                open(O, "a").write(json.dumps(dict(p=p, arm=a, seed=s, th=TH, wall=round(time.time() - t0, 2), res=json.loads(js[-1]) if js else None)) + "\n")
finally: M.unlink(missing_ok=True)

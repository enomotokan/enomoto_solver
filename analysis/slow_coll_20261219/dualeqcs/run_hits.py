"""ふるい (sieve.jsonl) でかかった問題だけ、既定 (D) と ENOMOTO_MIP_DUALEQ_CS=1 (CS) を 1T・4T・種 1・600 秒で交互に。
出力 res_hits.jsonl (続きから)。目的の刻みのログ行 (objective step) と DUALEQ の行も残す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
D = Path(__file__).parent
OUT = D / "res_hits.jsonl"
hits = [r["problem"] for r in map(json.loads, open(D / "sieve.jsonl")) if r.get("kcs")]
done = {(r["problem"], r["cfg"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for th in ("1", "4"):
    for p in hits:
        for arm in ("D", "CS"):
            cfg = f"{arm}_t{th}"
            if (p, cfg) in done: continue
            mps = rb.fetch(p, WT / ".miplib_cache")
            env = dict(os.environ, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1")
            if arm == "CS": env["ENOMOTO_MIP_DUALEQ_CS"] = "1"
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", th],
                                env=env, capture_output=True, text=True, timeout=900)
            try: res = json.loads(pr.stdout.strip().splitlines()[-1])
            except Exception: res = {"status": "crash", "rc": pr.returncode}  # noqa: BLE001
            info = [l for l in pr.stderr.splitlines() if re.search(r"DUALEQ|objective step with", l)][:6]
            res.pop("trace", None)
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "cfg": cfg, "seed": 1, "tl": 600, "result": res, "info": info, "wall": round(time.time() - t0, 1)}) + "\n")
            print(p, cfg, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), info[-1:] if info else "", flush=True)

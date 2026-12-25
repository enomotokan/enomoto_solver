"""neos-960392 1T が旧 a705edf3b9 より遅くなった原因の切り分け: python3 n96.py 作業木 札 "K=V K=V" [種,種] → res_n96.jsonl (1T は決定的。根で終われば 0 ノード)。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
t, tag, kv = Path(sys.argv[1]), sys.argv[2], dict(x.split("=", 1) for x in sys.argv[3].split()); out = []
src = subprocess.run(["git", "-C", str(t), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
for s in sys.argv[4].split(",") if len(sys.argv) > 4 else "145":
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(t / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": s} | kv
    q = subprocess.run([sys.executable, str(t / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch("neos-960392", W / ".miplib_cache")), "--time-limit", "120", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    x = json.loads(q.stdout.strip().splitlines()[-1]); out.append(f"種{s} {x['time']:.1f}s {x['nodes']}節")
    with open(D / "res_n96.jsonl", "a") as f: f.write(json.dumps({"tag": tag, "src": src, "env": kv, "s": int(s), "result": x}) + "\n")
print(tag, src, kv, " | ".join(out), flush=True)

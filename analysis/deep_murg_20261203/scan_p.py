"""P の 58 問で ENOMOTO_MIP_SMS=pqt の検出の数を見る (前処理の後で止める)。python scan_p.py 出力"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
out = D / sys.argv[1]
for p in PROBS:
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_SMS="pqt", ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=900)
    m = re.findall(r"SMS: (\d+) machines \((\d+) jobs\), (\d+) position rows", r.stderr)
    rec = {"problem": p, "sms": m}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)

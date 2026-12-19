"""INFRINS が働く問題を探す: P の 58 問を `ENOMOTO_MIP_INFRINS=1`・1 スレッド・種 1・30 秒で解き、ログの INFRINS 行を数える。
python scan_infrins.py 出力"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
out = D / sys.argv[1]
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_INFRINS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "30", "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=400)
    lines = [l for l in r.stderr.splitlines() if "INFRINS" in l]
    after = [l for l in r.stderr.splitlines() if "[RINS]" in l][:2]
    rec = {"problem": p, "infrins": lines[:4], "rins_inc": after}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(p, len(lines), after[:1], flush=True)

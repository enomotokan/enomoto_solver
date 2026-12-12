"""ダイビングがよく失敗する問題を探す: 58 問 (analysis/cbcimpl_20261029/probs.py) を ENOMOTO_MIP_DIVENOGOOD=1・1 スレッド・種 1・TL 秒で解き、
`MIP: DIVENOGOOD` の行の数を scan.jsonl に 1 問 1 行で書く。python scan.py [TL (既定 20)]"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
TL = sys.argv[1] if len(sys.argv) > 1 else "20"
OUT = D / "scan.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_DIVENOGOOD": "1"})
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", "1"],
                        cwd=WT, env=env, capture_output=True, text=True, timeout=float(TL) + 120)
    line = next((l for l in pr.stderr.splitlines() if "DIVENOGOOD" in l), "")
    nums = [int(x) for x in re.findall(r"\b(\d+)\b", line)]
    r = {"problem": p, "line": line.strip(), "nums": nums, "status": next((l for l in pr.stderr.splitlines() if l.startswith("MIP: solve returned")), "")}
    with OUT.open("a") as f:
        f.write(json.dumps(r) + "\n")
    print(p, nums, flush=True)

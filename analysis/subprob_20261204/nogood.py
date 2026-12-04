"""5 節: 発見法のサブ MIP の nogood の診断 (`ENOMOTO_MIP_SUBNOGOOD_DIAG`)。1 スレッド・種 1・60 秒で各問題を解き、ログの `SUBNOGOOD:` の行を
nogood.jsonl に取る (再スタートがあれば求解ごとに 1 行出る。全部残す)。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["mas76", "neos-911970", "markshare_4_0", "roll3000", "qiu", "binkar10_1", "30n20b8"]
OUT = D / "nogood.jsonl"
for p in PROBS:
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_SUBNOGOOD_DIAG="1")
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=900)
    res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    lines = [l for l in r.stderr.splitlines() if l.startswith("SUBNOGOOD:")]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "result": res, "subnogood": lines}) + "\n")
    print(p, res.get("status"), res.get("time"), res.get("nodes"), *[l[:300] for l in lines], flush=True)

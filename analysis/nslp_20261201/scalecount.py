"""P の 58 問で、根の LP の尺度の判断が試作 `ENOMOTO_MIP_ROOTLP_SCALE_IMPROVE` で変わる問題を数える (13 節)。
各問題を 1 スレッドで前処理の後の最初の尺度の判断まで回し (`ENOMOTO_MIP_ROOTLP_SCALE_COUNT`)、行・列・係数の幅・改善の係数を書く。
python scalecount.py 出力.jsonl"""
import json, os, re, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
sys.path.insert(0, str(WT / "scripts"))
from probs import PROBS  # noqa: E402
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1])
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
for p in PROBS:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_ROOTLP_SCALE_COUNT": "1"})
    try:
        pr = subprocess.run([str(WT / ".venv/bin/python"), str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=600)
        m = re.search(r"ROOTLP_SCALE_COUNT (\{.*\})", pr.stderr)
        r = json.loads(m.group(1)) if m else {"none": True}
    except subprocess.TimeoutExpired:
        r = {"killed": True}
    if "rows" in r:
        r["old"] = r["rows"] >= 10000 and r["range"] >= 1e4
        r["new1"] = r["rows"] >= 10000 and r["improve"] >= 1.0
        r["new2"] = r["improve"] >= 1.0
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, **r}) + "\n")
    print(p, r, flush=True)

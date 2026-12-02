"""案 6・7 の試作 (PRBDUAL・IMPLAGG) が働く問題を探す: P の 58 問を両方付けて前処理の後で止め (STOP_AFTER_SYM)、ログの数を集める。
python scan_pi.py 出力"""
import json, os, re, subprocess, sys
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
    env.update(ENOMOTO_MIP_PRBDUAL="1", ENOMOTO_MIP_IMPLAGG="1", ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=900)
    pd = [tuple(map(int, m.groups())) for m in re.finditer(r"PRBDUAL: (\d+) dual fixings in branches, (\d+) branches infeasible by them, (\d+) bounds", r.stderr)]
    ia = [int(m.group(1)) for m in re.finditer(r"IMPLAGG: (\d+) coefficients", r.stderr)]
    rec = {"problem": p, "prbdual": pd, "implagg": ia}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)

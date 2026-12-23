"""試作 G (根のダイビングと Feasibility Pump の LP 反復の予算) の段 0: 学べる信号があるかを数えるためのログ取り。
python3 analysis/dynparam_20261223/heurbudget_scan.py 組 [秒] [種] [作業木]
組は p58 か tgt (analysis/structheur_20261218/f1t_shards.json)。1T・ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_FP_STATS=1 で解き、
根の解探しの行だけを heurbudget_logs/<組>_s<種>/<問題>.log に残す (止めても同じコマンドで続きから回る)。drop_caches は呼ばない。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
G = sys.argv[1]
TL = float(sys.argv[2]) if len(sys.argv) > 2 else 120.0
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
WT = Path(sys.argv[4]) if len(sys.argv) > 4 else D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
probs = json.loads((D.parent / "structheur_20261218/f1t_shards.json").read_text())[G]
OUT = D / "heurbudget_logs" / f"{G}_s{SEED}"
OUT.mkdir(parents=True, exist_ok=True)
KEEP = re.compile(r"RHBUDGET|dive|root heuristic|FP_STATS|FP stage|pump|locks|clique|vbounds|incumbent|MIP-INC|solve returned|commit")
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
for p in probs:
    f = OUT / f"{p}.log"
    if f.exists():
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(SEED), "OPENBLAS_NUM_THREADS": "1",
                "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_FP_STATS": "1", "ENOMOTO_MIP_TRACE_INC": "1", "PYTHONPATH": str(WT / "python")})
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
    res = [l for l in r.stdout.splitlines() if l.startswith("{")]
    f.write_text(f"commit {COMMIT}\n" + "\n".join(l for l in r.stderr.splitlines() if KEEP.search(l)) + "\n" + (res[-1] if res else "crash") + "\n")
    print(p, (res[-1][:120] if res else "crash"), flush=True)

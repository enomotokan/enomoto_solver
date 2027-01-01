"""全問で前処理の終わりの固定の本数・手間を数える (数えたら終わる): python3 survey.py <作業木> <秒> <並び> 問題の一覧 → survey.jsonl (環境変数 OUT)。1T・種 1、値は環境変数 ZC (既定 atx)"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT = Path(sys.argv[1]).resolve(); TL = int(sys.argv[2]); out = D / os.environ.get("OUT", "survey.jsonl")
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_ZEROCOL=os.environ.get("ZC", "atx"))
    f = next((R / ".miplib_cache").glob(p + ".mps*")); t = time.time()
    try:
        q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=TL + 120)
        z = [l[14:] for l in (q.stdout + q.stderr).splitlines() if "ZEROCOL" in l]; end = "ok"
    except subprocess.TimeoutExpired: z, end = [], "timeout"
    open(out, "a").write(json.dumps(dict(p=p, wall=round(time.time() - t, 1), end=end, z=z)) + "\n"); print(p, end, round(time.time() - t, 1), *z, flush=True)
with ThreadPoolExecutor(int(sys.argv[3])) as ex: list(ex.map(one, [p for p in open(sys.argv[4]).read().split() if p not in done]))

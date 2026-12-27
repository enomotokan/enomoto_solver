"""根の解探し 1 本ごとの予算と使った量 (診断 ENOMOTO_MIP_DEBUG_RHSTAT の RHBUD・RHSUB の行) を集める (1T・種 1)。
python3 scan.py 問題の一覧 結果.jsonl [秒 60] [並列数 4]。続きから回る。並列に回すと秒は伸びるので、秒の判定は直列で取り直す。"""
import json, os, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[2]; L = open(sys.argv[1]).read().split(); OUT = Path(sys.argv[2]).resolve()
TL = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0; NP = int(sys.argv[4]) if len(sys.argv) > 4 else 4
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set(); LK = threading.Lock()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(M / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_RHSTAT="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
def go(p):
    if p in done: return
    try:
        r = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=TL * 3 + 300)
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]
        d = {"problem": p, "np": NP, "tl": TL, "result": json.loads(js[-1]) if js else {"status": "crash"}, "rows": [l for l in r.stderr.splitlines() if l.startswith(("RHBUD\t", "RHSUB\t", "RHSTAT main")) or "ROOTCAP" in l]}
    except subprocess.TimeoutExpired: d = {"problem": p, "result": {"status": "hang"}, "rows": []}
    with LK: open(OUT, "a").write(json.dumps(d) + "\n")
with ThreadPoolExecutor(NP) as ex: list(ex.map(go, L))

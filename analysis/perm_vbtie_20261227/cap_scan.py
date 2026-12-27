"""固定の手間の上限 (20 × 非零 + 100 万) に着いた回を、場所ごとに数える (診断 ENOMOTO_MIP_DYNCOUNT。時間は見ない)。
python3 cap_scan.py 問題の一覧 結果.jsonl [秒 (既定 30)] [並列数 (既定 4)] [印 (ENOMOTO_MIP_NOCONST の値)]。続きから回る。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[2]; L = open(sys.argv[1]).read().split(); OUT = Path(sys.argv[2]).resolve()
TL = sys.argv[3] if len(sys.argv) > 3 else "30"; NP = int(sys.argv[4]) if len(sys.argv) > 4 else 4
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set(); LK = threading.Lock()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(M / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DYNCOUNT="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
if len(sys.argv) > 5: env["ENOMOTO_MIP_NOCONST"] = sys.argv[5]
def go(p):
    if p in done: return
    try:
        r = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=float(TL) * 3 + 200)
        m = re.findall(r'"([ms]):(WC_\w+)":\[(\d+), (\d+), (\d+)', r.stderr); js = [l for l in r.stdout.splitlines() if l.startswith("{")]
        d = {"problem": p, "status": json.loads(js[-1]).get("status") if js else "crash", "found": bool(re.search("DYNPRE", r.stderr)), "cap": {f"{a}:{k}": [int(n), int(h), int(f)] for a, k, n, h, f in m}}
    except subprocess.TimeoutExpired: d = {"problem": p, "status": "hang", "found": False, "cap": {}}
    with LK: open(OUT, "a").write(json.dumps(d) + "\n")
with ThreadPoolExecutor(NP) as ex: list(ex.map(go, L))

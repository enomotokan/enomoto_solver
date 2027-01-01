"""書き出し: python3 run_dump.py <置き場> [秒=60] [問題 ...]。4 本並べ、1T、種 1。木に入ったら止める。結果は dump.jsonl。"""
import glob, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from probs import ALL
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(os.environ.get("PROJCUT_WT", "/home/user/es_projcut"))
S = Path(sys.argv[1]); S.mkdir(exist_ok=True); TL = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0; P = sys.argv[3:] or ALL
ENV = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_THREADS": "1"}
def one(p):
    t = time.time(); pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"], env=ENV | {"ENOMOTO_MIP_PROJCUT_DUMP": str(S / p), "ENOMOTO_MIP_NODE_LIMIT": "1"}, stdout=subprocess.PIPE, stderr=open(S / f"{p}.log", "w"), text=True, cwd="/")
    k = threading.Timer(TL + 60, pr.kill); k.start(); out = pr.stdout.read(); pr.wait(); k.cancel()
    try: r = json.loads(out.strip().splitlines()[-1]); r = {k: r.get(k) for k in ("status", "objective", "bound", "root_bound", "root_lp_value")}
    except Exception: r = dict(status="なし", rc=pr.returncode)
    r = dict(problem=p, secs=round(time.time() - t, 1), ndump=len(glob.glob(glob.escape(str(S / p)) + "_[0-9][0-9][0-9].bin")), **r)
    with open(D / "dump.jsonl", "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r["ndump"], r["secs"], r["status"], r.get("root_bound"), flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))

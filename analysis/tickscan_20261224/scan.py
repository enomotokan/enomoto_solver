"""手間の数え漏れの一覧 (HEAD5 の依頼): 段ごとの正味の CPU 秒と手間 (診断 ENOMOTO_MIP_TKSCAN) を 1T・種 1 で集める。
python3 scan.py <python の置き場> <問題の一覧.json> <秒> <出力.jsonl> [並列数=4] [NAME=VALUE ...]。続きから回る。CPU 秒の比を見るだけなので並べて回す (秒の比べには使わない)。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
py, probs, tl, out = Path(sys.argv[1]), json.load(open(sys.argv[2])), sys.argv[3], Path(sys.argv[4]); par = int(sys.argv[5]) if len(sys.argv) > 5 else 4
ex = dict(a.split("=", 1) for a in sys.argv[6:])
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TKSCAN="1", PYTHONPATH=str(py), **ex)
def one(p):
    mps = rb.fetch(p, R / ".miplib_cache"); t0 = time.time()
    pr = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    tk = next((json.loads(l[7:]) for l in pr.stderr.splitlines() if l.startswith("TKSCAN {")), None)
    res = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    fj = [l for l in pr.stderr.splitlines() if "PRECHAIN L: 1-thread" in l]
    with open(out, "a") as f: f.write(json.dumps({"problem": p, "tl": float(tl), "env": ex, "result": res, "tk": tk, "pre1t": fj, "wall": round(time.time() - t0, 1)}) + "\n")
    print(p, res.get("status"), round(time.time() - t0, 1), flush=True)
with ThreadPoolExecutor(par) as e: list(e.map(one, [p for p in probs if p not in done]))

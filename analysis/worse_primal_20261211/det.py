"""PRELCG の壁時計の安全網 (lcg.rs の `wall_net`) の決定性の確かめ: リポジトリの根から python analysis/worse_primal_20261211/det.py [並べる数]
P58 (analysis/cbcimpl_20261029/probs.py) × 1T × 種 1 × 60 秒を、入れた版で 2 回ずつ解き、状態・目的値・ノード数の一致を見る。
ENOMOTO_* は外し、OPENBLAS_NUM_THREADS=1。済んだ行は飛ばす。結果は res_det.jsonl。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
TL = 60
OUT = Path(__file__).parent / "res_det.jsonl"
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
done = {(r["problem"], r["rep"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()


def run(key):
    p, rep = key
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1")
    cmd = [sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"]
    t = time.time()
    try:
        pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=TL * 3 + 60)
        res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode}
    except subprocess.TimeoutExpired:
        res = {"status": "killed"}
    row = {"problem": p, "rep": rep, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "wall": round(time.time() - t, 1), "commit": COMMIT}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, rep, res.get("status"), res.get("objective"), res.get("nodes"), flush=True)


todo = [(p, rep) for rep in (1, 2) for p in PROBS if (p, rep) not in done]
with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as ex:
    list(ex.map(run, todo))

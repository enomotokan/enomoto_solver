"""段 A の補い: 狙いの 40 問で、1T・種 1・60 秒の rf が ROWFOLD fj を発動するかだけを見る (発動の頻度の下調べ)。出力 trig1t.jsonl。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
T = json.loads((D / "shards_a.json").read_text())["targets"]
OUT = D / "trig1t.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
for p in T:
    if p in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_ROWFOLD="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1")
    mps = rb.fetch(p, WT / ".miplib_cache"); t0 = time.time()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", "1"], cwd=WT, env=env, capture_output=True, text=True, timeout=400)
    lines = [l.strip()[:500] for l in pr.stderr.splitlines() if "ROWFOLD" in l]
    try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash"}  # noqa: BLE001
    with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "result": res, "rowfold": lines, "wall": round(time.time() - t0, 1)}) + "\n")
    print(p, res.get("status"), res.get("objective"), res.get("first_solution_time"), len(lines), flush=True)

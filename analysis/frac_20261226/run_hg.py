"""HiGHS (highspy 1.16.1) で、run_s6.py と同じ形の作業表を解く (並べ替えた P58 の対照、親の依頼、2026-12-27)。
python3 run_hg.py jobs.json res.jsonl <作業木>
jobs.json は [[問題, 種, 秒, 札, {}], ...]。1 本ずつ (直列)、threads=1、mip_rel_gap=0 (worker_highs の既定)、random_seed=種。
続きから回る (札・問題・種で重複を見る)。HiGHS のログは ../removeC_20261224/logs/<札>_<問題>_s<種>.log.gz に残す。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); WT = Path(sys.argv[3])
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
import highspy  # noqa: E402
LOGS = D.parent / "removeC_20261224" / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
VER = f"highspy {highspy.Highs().version()}" if hasattr(highspy.Highs(), "version") else "highspy"
for p, seed, tl, tag, extra in JOBS:
    if (tag, p, seed) in done: continue
    mps = rb.fetch(p, MAIN / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=f"random_seed={seed}")
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-highs", str(mps), "--time-limit", str(tl), "--threads", "1"],
                           env=env, cwd="/", capture_output=True, text=True, timeout=tl * 3 + 300)
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]; log = r.stdout + r.stderr
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
    except subprocess.TimeoutExpired as e:
        res = {"status": "hang"}; log = (e.stdout or b"").decode(errors="replace")
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}.log.gz", "wt") as f: f.write(log)
    open(OUT, "a").write(json.dumps({"tag": tag, "problem": p, "seed": seed, "tl": tl, "threads": 1, "env": extra, "src": VER, "wall": round(time.time() - t0, 1), "result": res}) + "\n")
    print(time.strftime("%H:%M:%S"), tag, p, seed, res.get("status"), res.get("nodes"), res.get("time"), flush=True)

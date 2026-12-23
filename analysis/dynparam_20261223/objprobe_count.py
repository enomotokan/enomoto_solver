"""OBJPROBE の門・見切りに当たる回を数える (1T・種 1・ENOMOTO_MIP_LOG=1)。続きから回る。引数: 秒 出力 [追加の環境変数 k=v ...]"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
MAIN = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb
tl = float(sys.argv[1]); OUT = Path(sys.argv[2]); extra = dict(a.split("=", 1) for a in sys.argv[3:])
J = json.load(open(MAIN / "analysis/treeinc_20261222/jobs_p58gr_t4_s2.json"))
probs = [x[0] for x in J if x[4] == "p58_def_t4"]
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
L = Path(__file__).parent / "logs"
for p in probs:
    if p in done: continue
    mps = rb.fetch(p, MAIN / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(MAIN / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", **extra)
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, text=True, timeout=tl * 1.5 + 120, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash"})
    tag = "_".join(f"{k[-12:]}{v}" for k, v in extra.items()) or "def"
    with gzip.open(L / f"{tag}_{p}.log.gz", "wt") as f: f.write(pr.stdout + "\n" + pr.stderr)
    lines = [l for l in pr.stderr.splitlines() if "root objective probing" in l or "OBJPROBE p:" in l]
    with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "extra": extra, "status": res.get("status"), "time": res.get("time"), "wall": round(time.time() - t0, 1), "lines": lines}) + "\n")
    print(p, res.get("status"), res.get("time"), len(lines), flush=True)

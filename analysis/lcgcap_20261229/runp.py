"""python3 runp.py jobs.json 出力.jsonl 作業木 並走: 1T/4T の走を並べて回す (手間は決定的なので数え・道筋の比べ用。秒を比べるときは並走 1)。
jobs は [[問題か .mps の道, 種, 秒, スレッド, 札, {環境変数}], ...]。続きから回る。ログは logs/<札>_<問題>_s<種>_t<スレッド>.log.gz"""
import gzip, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[3]); OUT = Path(sys.argv[2]); PAR = int(sys.argv[4])
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LIMIT = float(os.environ.get("LIMIT", "6700")); T0 = time.time(); (D / "logs").mkdir(exist_ok=True)
key = lambda r: (r["tag"], r["p"], r["seed"], r["th"])
done = {key(json.loads(l)) for l in open(OUT)} if OUT.exists() else set()
def one(job):
    p, seed, tl, th, tag, extra = job
    q = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache"); name = q.stem if p.endswith(".mps") else p
    if (tag, name, seed, th) in done or time.time() - T0 > LIMIT: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS=str(th), **extra)
    t = time.time(); out = err = ""
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(q), "--time-limit", str(tl), "--threads", str(th)], env=env, capture_output=True, text=True, timeout=tl * 1.5 + 120, cwd="/")
        out, err, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e: rc = "timeout"; err = (e.stderr or b"").decode(errors="replace")
    res = {"status": "crash", "rc": rc}
    for l in reversed(out.splitlines()):
        if l.startswith("{"): res = json.loads(l); break
    with gzip.open(D / "logs" / f"{tag}_{name}_s{seed}_t{th}.log.gz", "wt") as f: f.write(out + "\n" + err)
    with open(OUT, "a") as f: f.write(json.dumps({"tag": tag, "p": name, "seed": seed, "th": th, "tl": tl, "env": extra, "src": (WT / "SRC").read_text().strip(), "wall": round(time.time() - t, 1), "r": res}) + "\n")
    print(tag, name, seed, th, res.get("status"), res.get("time"), res.get("nodes"), res.get("objective"), res.get("bound"), flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, json.load(open(sys.argv[1]))))

"""木の下界の進みの比べ (2026-12-01): python run.py 名札 '環境変数=値,...' 問題[,問題..] [スレッド 4] [秒 600]
当方を ENOMOTO_MIP_LOG=1 で解き、res.jsonl に足す (同じ (名札, 問題) は飛ばす)。ログは logs/問題_名札.log.gz (3 MB を超えたら頭 4000 行と尻 1000 行)。
環境変数は '-' なら既定。ほかの ENOMOTO_ は外す。ソルバーは同時に 1 つ。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
tag, envs, probs = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
th = sys.argv[4] if len(sys.argv) > 4 else "4"
tl = sys.argv[5] if len(sys.argv) > 5 else "600"
OUT = D / "res.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
W = Path("/home/user/bigwork/tb"); W.mkdir(parents=True, exist_ok=True)
done = set()
if OUT.exists():
    done = {(json.loads(l)["tag"], json.loads(l)["problem"]) for l in OUT.read_text().splitlines() if l.strip()}
import enomoto_solver
BUILD = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=Path(enomoto_solver.__file__).resolve().parents[2], capture_output=True, text=True).stdout.strip()
for p in probs:
    if (tag, p) in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
    if envs != "-":
        env.update(dict(kv.split("=", 1) for kv in envs.split(",")))
    logf = W / f"{p}_{tag}.log"
    t0 = time.time()
    with open(logf, "w") as lf:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=lf, text=True, timeout=int(tl) + 300)
        lf.write(pr.stdout)
    try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    b = logf.read_bytes(); z = gzip.compress(b)
    if len(z) > 3 << 20:
        ls = b.decode(errors="replace").splitlines()
        z = gzip.compress(("\n".join(ls[:4000] + [f"---- {len(ls) - 5000} 行を略 ----"] + ls[-1000:]) + "\n").encode())
    (LOGS / f"{p}_{tag}.log.gz").write_bytes(z); logf.unlink()
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "env": envs, "problem": p, "threads": th, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "build": BUILD,
                            "at": time.strftime("%H:%M:%S")}) + "\n")
    print(tag, p, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), res.get("time"), flush=True)

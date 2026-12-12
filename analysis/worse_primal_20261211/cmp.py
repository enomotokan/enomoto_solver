"""LCGTKX の確かめ (HEAD5: LCG で遅い ex10・qap10・n2seq36q が nolcg に近づくか): python analysis/worse_primal_20261211/cmp.py <組> [並べる数]
組 t1: 3 問 × {def, tkx, nolcg} × 1T、組 t4: 同じ × 4T。種 1、上限 300 秒。def・tkx は ENOMOTO_MIP_LOG=1 (ログだけ)。
nolcg は analysis/rel240d_20261209/cfg.py の NOLCG。結果は res_cmp.jsonl、ログは logs/cmp_*.log。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/rel240d_20261209"))
from cfg import NOLCG  # noqa: E402
TL = 300
PROBS = ["ex10", "qap10", "n2seq36q"]
CFG = {"def": {}, "tkx": {"ENOMOTO_MIP_LCGTKX": "1"}, "nolcg": dict(NOLCG)}
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
th = job[1:]
OUT = D / "res_cmp.jsonl"; LOG = D / "logs"; LOG.mkdir(exist_ok=True)
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", **CFG[c])
    if c != "nolcg":
        env["ENOMOTO_MIP_LOG"] = "1"
    lf = LOG / f"cmp_{p}_{c}_t{th}.log"
    t0 = time.time()
    with open(lf, "w") as f:
        subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                       cwd=WT, env=env, stdout=f, stderr=subprocess.STDOUT, text=True, timeout=TL + 300)
    try: res = json.loads([l for l in lf.read_text(errors="replace").splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash"}  # noqa: BLE001
    r = {"problem": p, "cfg": c, "threads": th, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, res.get("status"), res.get("time"), res.get("bound"), flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c) for p in PROBS for c in CFG if (p, c, th) not in done]))

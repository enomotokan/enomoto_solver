"""試作 `ENOMOTO_MIP_ROOTLP_PERTURB` の比べ (根の LP の秒と反復): python analysis/rootlp_iter_20261211/cmpr.py <t1|t4> [並べる数]
cmpk.py の写し。P58 と lcgproof の 19 問の和 × {def, p3 (`ROOTLP_PERTURB=3`), p10 (`=10`)} × 種 1 × 60 秒。`ENOMOTO_MIP_LOG=1` (行を出すだけ) をつけ、
最初の根の LP の行 (`MIP: root LP <値> (<反復> iters, <秒>s)`、時間切れなら `root LP stopped`) と手間 (`root LP work`) を拾う。結果は res_cmpr.jsonl。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
TL = 60
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
PROBS = P58 + [p for p in P19 if p not in P58]
CFG = {"def": {}, "p3": {"ENOMOTO_MIP_ROOTLP_PERTURB": "3"}, "p10": {"ENOMOTO_MIP_ROOTLP_PERTURB": "10"}}
job, par = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
th = job[1:]
OUT = D / "res_cmpr.jsonl"
done = {(r["problem"], r["cfg"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, c = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **CFG[c])
    t0 = time.time()
    root = None
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        for l in pr.stderr.splitlines():
            if root is None and l.startswith("MIP: root LP ") and " iters, " in l:
                w = l.split("(")[-1].rstrip(")").split()
                root = {"iters": int(w[0]), "secs": float(w[2].rstrip("s)"))}
            elif root is None and l.startswith("MIP: root LP stopped"):
                root = {"stopped": True}
            elif root is not None and "work" not in root and l.startswith("MIP: root LP work:"):
                root["work"] = float(l.split()[4])
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"problem": p, "cfg": c, "threads": th, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "root": root, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, c, th, res.get("status"), res.get("time"), root, flush=True)


with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, [(p, c) for p in PROBS for c in CFG if (p, c, th) not in done]))

"""csched008・csched007 の TREERENS の比べ: python run.py <タグ> <スレッド> <秒> <腕,...> [問題,...]。腕 def = 既定、tr = ENOMOTO_MIP_TREERENS=1。
並べる本数は 1T なら (問題 × 腕) の数、4T なら 1。結果は res.jsonl、ログは logs/ (git には入れない)"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
tag, th, tl, arms = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(",")
probs = sys.argv[5].split(",") if len(sys.argv) > 5 else ["csched008", "csched007"]
ARMS = {"def": {}, "tr": {"ENOMOTO_MIP_TREERENS": "1"}}
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def run(key):
    p, a = key
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **ARMS[a])
    lf = D / "logs" / f"{tag}_{p}_{a}_t{th}.log"
    t0 = time.time()
    with open(lf, "w") as f:
        subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", tl, "--threads", th],
                       cwd=WT, env=env, stdout=f, stderr=subprocess.STDOUT, text=True, timeout=int(tl) + 300)
    lines = lf.read_text(errors="replace").splitlines()
    res = json.loads([l for l in lines if l.startswith("{")][-1])
    first = next((l for l in lines if "new incumbent" in l), "")
    row = {"tag": tag, "problem": p, "arm": a, "threads": th, "tl": int(tl), "commit": COMMIT, "wall": round(time.time() - t0, 1),
           "first": first.split("(")[-2].split(")")[0] if first else None, "first_line": first[:160],
           **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}}
    with open(D / "res.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, a, th, row["first"], row["objective"], flush=True)


keys = [(p, a) for p in probs for a in arms]
with ThreadPoolExecutor(len(keys) if th == "1" else 1) as ex:
    list(ex.map(run, keys))

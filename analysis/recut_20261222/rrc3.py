"""recut の続き (HEAD5 の依頼): sct2・nexp-150-20-8-5・supportcase20 で、既定 (def) と ROOTRECUT (rrc、`ENOMOTO_MIP_ROOTRECUT=1`、不採用の試作) を比べる。
  python3 rrc3.py 種 [問題 ...] → res_rrc3.jsonl・logs/rrc3_<問題>_s<種>_<腕>.log.gz
1T・時間の上限 600 秒 (理由は README の 5 節)、`ENOMOTO_MIP_LOG=1`。同じ (問題, 種) の 2 腕は続けて同じ台で解く。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "res_rrc3.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
TL = int(os.environ.get("RRC3_TL", "600"))
ARMS = {"def": {}, "rrc": {"ENOMOTO_MIP_ROOTRECUT": "1"}}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
HOST = os.environ.get("RECUT_HOST", "?")
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
MARK = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
PROBS = ["sct2", "nexp-150-20-8-5", "supportcase20"]


def run(p, seed, arm):
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), **ARMS[arm])
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=TL + 300)
        out, err, stopped = pr.stdout, pr.stderr, False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); stopped = True
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    with gzip.open(LOGS / f"rrc3_{p}_s{seed}_{arm}.log.gz", "wt") as f: f.write(err)
    st = re.findall(r"^MIP: ROOTRECUT stats: (.*)$", err, re.M)
    runs = re.findall(r"^MIP: ROOTRECUT: .* root LP (\S+) -> (\S+) .*?, ([0-9.]+)s, tree rate", err, re.M)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "seed": seed, "arm": arm, "tl": TL, "stopped": stopped, "result": res, "rrc_stats": st[-1] if st else None,
                            "rrc_runs": runs, "wall": round(time.time() - t0, 1), "host": HOST, "src": SRC, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    r = res or {}
    print(p, seed, arm, r.get("status"), r.get("time"), r.get("objective"), r.get("bound"), r.get("root_bound"), (st[-1] if st else "")[:80], flush=True)


if __name__ == "__main__":
    MARK.write_text(f"pid {os.getpid()}\nwhat recut rrc3\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        seed = int(sys.argv[1])
        for p in sys.argv[2:] or PROBS:
            for arm in ARMS: run(p, seed, arm)
    finally:
        try:
            if MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
        except OSError: pass

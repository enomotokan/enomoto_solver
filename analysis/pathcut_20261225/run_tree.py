"""木まで回す比べ: python3 run_tree.py <版の作業木> <出力.jsonl> --threads N --seeds 1,2 --probs P58|a,b,c --arms def,tt2,... [--tl 300]
版の作業木 (コミット済み) の python/ と scripts/ で解く。同じ (問題, 種) の腕を続けて直列に。計測中の印 <git dir>/measuring を置く。済んだ組は飛ばす。"""
import argparse, atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
a = argparse.ArgumentParser(); a.add_argument("wt"); a.add_argument("out"); a.add_argument("--threads", type=int, default=1); a.add_argument("--seeds", default="1")
a.add_argument("--probs", default="P58"); a.add_argument("--arms", default="def,tt2"); a.add_argument("--tl", type=int, default=300); A = a.parse_args()
WT = Path(A.wt).resolve(); OUT = Path(A.out).resolve(); L = D / "logs_tree"; L.mkdir(exist_ok=True)
T = "ENOMOTO_MIP_PATHTIGHT"; M = "ENOMOTO_MIP_PATHMIX"
ARMS = {"def": {}, "tt": {T: "1"}, "tt2": {T: "2"}, "ttmix": {T: "1", M: "1"}, "tt2mix": {T: "2", M: "1"}}
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb, probs  # noqa: E402
PR = list(probs.PROBS) if A.probs == "P58" else A.probs.split(",")
def git(w, *c): return subprocess.run(["git", "-C", str(w), *c], capture_output=True, text=True).stdout.strip()
assert not git(WT, "status", "--porcelain", "--", "src", "python", "Cargo.toml", "Cargo.lock"), "版の作業木に未コミットの変更"
commit = git(WT, "rev-parse", "--short=10", "HEAD"); mk = Path(git(MAIN, "rev-parse", "--absolute-git-dir")) / "measuring"
mk.write_text(f"pid {os.getpid()}\nwhat pathcut t{A.threads}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: mk.exists() and mk.read_text().startswith(f"pid {os.getpid()}\n") and mk.unlink()); signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
done = {(r["p"], r["arm"], r["seed"], r["threads"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
for s in map(int, A.seeds.split(",")):
    for p in PR:
        for arm in A.arms.split(","):
            if (p, arm, s, A.threads) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1", **ARMS[arm])
            if A.threads > 1: env["ENOMOTO_MIP_THREADS"] = str(A.threads)
            t0 = time.time()
            r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", str(A.tl), "--threads", str(A.threads)], cwd="/", env=env, capture_output=True, text=True, errors="replace")
            with gzip.open(L / f"{p}_s{s}_t{A.threads}_{arm}.log.gz", "wt") as f: f.write(r.stderr)
            js = [l for l in r.stdout.splitlines() if l.startswith("{")]; res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
            res.pop("x", None); res.pop("trace", None)
            with open(OUT, "a") as f: f.write(json.dumps(dict(p=p, arm=arm, seed=s, threads=A.threads, tl=A.tl, commit=commit, result=res, wall=round(time.time() - t0, 1))) + "\n")
            print(p, arm, s, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), flush=True)
print("all-done")

"""解き直し: python3 run.py <版の作業木> <出力.jsonl> --tl 600|1800 (--probs a,b,c | --unsolved <前の.jsonl>) [--threads 4] [--seed 1] [--arm 名前:環境変数=値,...]... (腕は何本でも。同じ問題の腕を続けて回す。--probs P58 も可。--rotate で腕の順を問題ごとに 1 つずつずらす)
版の作業木 (コミット済み) の既定で 1 問ずつ直列に。計測中の印 <git dir>/measuring を置く。済んだ組は飛ばす。--unsolved は前の結果で解けなかった問題だけ。
ログは logs/<問題>_<腕>_tl<秒>.log.gz。暫定解の履歴は result.trace、下界の履歴 ([秒, ノード, 下界, 上界]) は行の lb。"""
import argparse, atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
a = argparse.ArgumentParser(); a.add_argument("wt"); a.add_argument("out"); a.add_argument("--tl", type=int, default=600); a.add_argument("--probs"); a.add_argument("--unsolved")
a.add_argument("--threads", type=int, default=4); a.add_argument("--seed", type=int, default=1); a.add_argument("--arm", action="append"); a.add_argument("--rotate", action="store_true"); A = a.parse_args()
WT = Path(A.wt).resolve(); OUT = Path(A.out).resolve(); L = D / "logs"; L.mkdir(exist_ok=True)
OK = ("optimal", "infeasible"); ARMS = [(x.partition(":")[0], dict(y.split("=", 1) for y in x.partition(":")[2].split(",") if y)) for x in (A.arm or ["def"])]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
if A.probs == "P58": sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029")); import probs; A.probs = ",".join(probs.PROBS)  # noqa: E401,E702
PR = A.probs.split(",") if A.probs else [r["p"] for r in map(json.loads, open(A.unsolved)) if r["result"]["status"] not in OK]
def git(w, *c): return subprocess.run(["git", "-C", str(w), *c], capture_output=True, text=True).stdout.strip()
assert not git(WT, "status", "--porcelain", "--", "src", "python", "Cargo.toml", "Cargo.lock"), "版の作業木に未コミットの変更"
commit = git(WT, "rev-parse", "--short=10", "HEAD"); mps = {p: rb.fetch(p, MAIN / ".miplib_cache") for p in PR}
mk = Path(git(MAIN, "rev-parse", "--absolute-git-dir")) / "measuring"
mk.write_text(f"pid {os.getpid()}\nwhat nearsolve tl{A.tl}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: mk.exists() and mk.read_text().startswith(f"pid {os.getpid()}\n") and mk.unlink()); signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
done = {(r["p"], r["arm"], r["seed"], r["threads"], r["tl"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
LB = re.compile(r"^MIP:\s+([\d.]+)s nodes\s+(\d+) open\s+\d+ lb (\S+) ub (\S+)")
def fl(s):
    try: return float(s)
    except ValueError: return None
for p, (arm, EV) in [(p, x) for i, p in enumerate(PR) for k in [i % len(ARMS) if A.rotate else 0] for x in ARMS[k:] + ARMS[:k]]:
    if (p, arm, A.seed, A.threads, A.tl) in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(A.seed), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", **EV)
    if A.threads > 1: env["ENOMOTO_MIP_THREADS"] = str(A.threads)
    t0 = time.time()
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps[p]), "--time-limit", str(A.tl), "--threads", str(A.threads)], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    with gzip.open(L / f"{p}_{arm}_s{A.seed}_t{A.threads}_tl{A.tl}.log.gz", "wt") as f: f.write(r.stderr)
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
    res.pop("x", None); res["trace"] = [[fl(w) for w in l.split()[1:3]] for l in r.stderr.splitlines() if l.startswith("MIP-INC ")]
    lb = [[float(m[1]), int(m[2]), fl(m[3]), fl(m[4])] for m in map(LB.match, r.stderr.splitlines()) if m]
    with open(OUT, "a") as f: f.write(json.dumps(dict(p=p, arm=arm, seed=A.seed, threads=A.threads, tl=A.tl, commit=commit, result=res, lb=lb, wall=round(time.time() - t0, 1))) + "\n")
    print(p, arm, A.seed, res.get("status"), res.get("time"), res.get("nodes"), res.get("objective"), res.get("bound"), flush=True)
print("all-done")

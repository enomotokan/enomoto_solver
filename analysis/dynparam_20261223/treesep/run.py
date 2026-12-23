"""試作 C (木の中の分離の入り切り、treesep.md) の計測: python3 run.py jobs.json res.jsonl --wt <作業木> [--threads N]
jobs.json は [[問題, 種, 秒, 腕, {環境変数}], ...] (同じ (問題, 種) の腕は続けて並べる)。続きから回る (腕・問題・種で重複を見る)。
- 作業木の python/ を PYTHONPATH で読み、作業木の scripts/run_miplib_benchmark.py の --worker-ours で解く。版は 作業木/SRC (なければ git) を記録する。
- ENOMOTO_* は外から受け取らない。ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種・ENOMOTO_MIP_THREADS=N、OPENBLAS_NUM_THREADS=1。
- 標準エラーを logs/<腕>_<問題>_s<種>_t<N>.log.gz に残す。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]


def _opt(name, dflt):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return dflt


WT = Path(_opt("--wt", str(MAIN))); TH = _opt("--threads", "1")
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["arm"], r["problem"], r["seed"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = (WT / "SRC").read_text().strip() if (WT / "SRC").exists() else subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat treesep {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass


atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LOG="1")
print("版", SRC, "作業木", WT, "残り", sum((a, p, s, int(TH)) not in done for p, s, tl, a, e in JOBS), flush=True)
for p, seed, tl, arm, extra in JOBS:
    if (arm, p, seed, int(TH)) in done: continue
    mps = rb.fetch(p, MAIN / ".miplib_cache")
    env = dict(env0); env["ENOMOTO_T_MIP_SEED"] = str(seed); env.update(extra)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", TH],
                            env=env, capture_output=True, text=True, timeout=tl * 1.5 + 120, cwd="/")
        out, errs, rc = pr.stdout, pr.stderr, pr.returncode
    except subprocess.TimeoutExpired as e:
        dec = lambda b: b.decode() if isinstance(b, bytes) else (b or "")
        out, errs, rc = dec(e.stdout), dec(e.stderr), "timeout"
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": rc}
    res.pop("solution", None)
    nca = next((l for l in errs.splitlines() if l.startswith("MIP: adaptive node cuts:")), None)
    with gzip.open(LOGS / f"{arm}_{p}_s{seed}_t{TH}.log.gz", "wt") as f: f.write(errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"arm": arm, "problem": p, "seed": seed, "threads": int(TH), "tl": tl, "env": extra, "src": SRC, "result": res, "nca": nca,
                            "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}, ensure_ascii=False) + "\n")
    print(arm, p, seed, res.get("status"), res.get("time"), res.get("nodes"), flush=True)

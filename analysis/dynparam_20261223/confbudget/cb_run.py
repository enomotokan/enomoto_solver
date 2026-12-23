"""成果版の試作 B (矛盾の解析の手間の割合・節の池の大きさ、HwBw、HEAD5 の依頼 2026-12-23) の計測。
  python3 cb_run.py jobs.json res.jsonl [作業木]
jobs.json は [[問題, 種, スレッド, 秒, 腕, {追加の環境変数}], ...]。続きから回る ((問題, 種, スレッド, 腕) で重複を見る)。
- 作業木 (既定はこのリポジトリ) の python/ を PYTHONPATH で読む。ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_DYNCOUNT=1・ENOMOTO_T_MIP_SEED=種。
- 行に残すもの: 結果、DYNCOUNT の行 (辞書)、CONFDEEP の行。ログ全体は logs/<腕>_<問題>_s<種>_t<スレッド>.log.gz。
- OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["problem"], r["seed"], r["threads"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") not in ("crash",)} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat confbudget {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DYNCOUNT="1")
for p, seed, th, tl, arm, extra in JOBS:
    if (p, seed, th, arm) in done: continue
    mps = rb.fetch(p, MAIN / ".miplib_cache")
    env = dict(env0, ENOMOTO_T_MIP_SEED=str(seed), **extra)
    if th > 1: env["ENOMOTO_MIP_THREADS"] = str(th)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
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
    res.pop("x", None); res.pop("trace", None)
    dc = None
    for l in errs.splitlines():
        m = re.search(r"DYNCOUNT (\{.*\})", l)
        if m:
            try: dc = json.loads(m.group(1))
            except Exception: dc = m.group(1)
    deep = [l.strip()[:600] for l in errs.splitlines() if "CONFDEEP" in l or "TREECONF" in l]
    with gzip.open(LOGS / f"{arm}_{p}_s{seed}_t{th}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "seed": seed, "threads": th, "tl": tl, "arm": arm, "env": extra, "src": SRC, "result": res, "dyncount": dc, "deep": deep,
                            "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(arm, p, seed, th, res.get("status"), res.get("time"), res.get("nodes"), dc if not isinstance(dc, dict) else {k: v for k, v in dc.items() if k.startswith("conf")}, flush=True)

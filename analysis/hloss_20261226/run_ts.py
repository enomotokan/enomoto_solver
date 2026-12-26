"""run.py の写しで、ログの各行の頭に、始めてからの通しの秒 [秒] を付ける (段の内訳を取るため、parse_ts.py)。
hloss (HiGHS に負けている問題の測り直し、HEAD5 12-26 の依頼、BOUNDGAP) の台本。analysis/losses2_20261225/run.py の写しで、計測中の印の名前と版の読み方だけ変えた。
run_pre.py の写しに、最大 RSS (VmHWM を 0.5 秒おきに読む、analysis/vsold_20261225/run.py と同じ) を max_rss_mb として足したもの (GU3W、2026-12-25)。
束 b3・b4・b9 の走 (analysis/dynparam_20261223/run_dc.py の写し)。python3 run_pre.py jobs.json res.jsonl [作業木]
jobs.json は [[問題, ソルバー (ours|highs), 種, 秒, 札, {追加の環境変数}], ...]。続きから回る (札・問題・種・ソルバーで重複を見る)。
- 当方: 作業木 (既定 ../../../es_rb) の python/ を PYTHONPATH で読み、ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種。stderr 全体を
  logs/<札>_<問題>_s<種>_ours.log.gz に残す。
- HiGHS: highspy 1.16.1、ENOMOTO_BENCH_HIGHS_LOG=1、random_seed=種 (ENOMOTO_BENCH_HIGHS_OPT に足す)。ログ全体を残す。
- 1T、OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import threading, atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = (WT / "commit").read_text().strip()[:10] if (WT / "commit").exists() else ""
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat hloss {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"; env0["PYTHONPATH"] = str(WT / "python")
for p, solver, seed, tl, tag, extra in JOBS:
    if (tag, Path(p).stem if p.endswith(".mps") else p, seed, solver) in done: continue
    mps = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache")
    if p.endswith(".mps"): p = Path(p).stem
    env = dict(env0)
    if solver == "ours":
        env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    else:
        env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        env["ENOMOTO_BENCH_HIGHS_OPT"] = ",".join(filter(None, [f"random_seed={seed}", extra.pop("HIGHS_OPT", "")]))
    # 追加の環境変数の THREADS (2026-12-23、GZRx が足した): スレッド数 (既定 1)。ENOMOTO_MIP_THREADS にも入れる。ログの名前に _t<数> を付ける
    extra = dict(extra); th = str(extra.pop("THREADS", 1)); env["ENOMOTO_MIP_THREADS"] = th
    env.update(extra)
    t0 = time.time(); hwm = [0]
    try:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(tl), "--threads", th],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
        def _watch(pid=pr.pid, h=hwm):
            while True:
                try: h[0] = max(h[0], next(int(l.split()[1]) for l in open(f"/proc/{pid}/status") if l.startswith("VmHWM")))
                except (OSError, StopIteration): return
                time.sleep(0.5)
        threading.Thread(target=_watch, daemon=True).start()
        buf = {"o": [], "e": []}
        def _rd(st, k, stamp):
            for l in st: buf[k].append(f"[{time.time() - t0:8.2f}] {l}" if stamp else l)
        ths = [threading.Thread(target=_rd, args=(pr.stdout, "o", solver == "highs"), daemon=True), threading.Thread(target=_rd, args=(pr.stderr, "e", True), daemon=True)]
        for x in ths: x.start()
        rc = pr.wait(timeout=tl * 1.5 + 120)
        for x in ths: x.join()
        out, errs = "".join(buf["o"]), "".join(buf["e"])
    except subprocess.TimeoutExpired:
        pr.kill(); out, errs = "".join(buf["o"]), "".join(buf["e"]); rc = "timeout"
    res = None
    for l in reversed(out.strip().splitlines()):
        l = l.split("] ", 1)[-1] if l.startswith("[") else l
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": rc}
    dc = next((json.loads(l[9:]) for l in errs.splitlines() if l.startswith("DYNCOUNT {")), None)
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}{'' if th == '1' else '_t' + th}_{solver}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "solver": solver, "seed": seed, "tl": tl, "env": extra, "threads": int(th), "src": SRC, "max_rss_mb": round(hwm[0] / 1024), "result": res, "dyncount": dc, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, solver, res.get("status"), res.get("time"), res.get("bound"), flush=True)

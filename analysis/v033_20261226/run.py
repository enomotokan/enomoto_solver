"""v033: 公開版 0.3.3 (A = fa02a539c6) と開発版の先端 (B = 835b6167d0、2026-12-25 23:30 に固定) の比べ (HEAD5 2026-12-25、GGo5)。
analysis/vsold_20261225/run.py の写しで、違いは版 (HASH) と作業木の既定 (A = ../es_v033、B = ../es_tip) だけ。
以下は元の説明: """
"""vsold (HiGHS との比べに使った版 A = a705edf3b9 と、今の先端 B = 2743ffef5 を直接比べる、利用者の問い・HEAD5 2026-12-25)。
python3 run.py <作業表> <結果.jsonl>。analysis/lcgol_20261224/run_ab.py の写しで、違いは腕ごとに作業木を選ぶことだけ
(札 A は WT_A (既定 ../../../es_vsA)、札 B は WT_B (既定 ../../../es_vsB))。始めに作業木の版と、.so が target/release/lib_core.so と同じかを確かめる。
最大 RSS (VmHWM を 0.5 秒おきに読む) を max_rss_mb に記録。1 本ずつ直列、OPENBLAS_NUM_THREADS=1。続きから回る。
以下は元の説明: """
"""LCGOBJSTEP=ol の比べ (analysis/tickscan_20261224/run_ab.py の写しに、最大 RSS (VmHWM を 0.5 秒おきに読む) の記録 max_rss_mb を足した)。
tickscan: P58 の腕の比べ (analysis/dynparam_20261223/run_dc.py の写し) (analysis/treeinc_20261222/run_p58.py の写し)。python3 run_dc.py jobs.json res.jsonl [作業木]
jobs.json は [[問題, ソルバー (ours|highs), 種, 秒, 札, {追加の環境変数}], ...]。続きから回る (札・問題・種・ソルバーで重複を見る)。
- 当方: 作業木 (既定 ../../../es_rb) の python/ を PYTHONPATH で読み、ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種。stderr 全体を
  logs/<札>_<問題>_s<種>_ours.log.gz に残す。
- HiGHS: highspy 1.16.1、ENOMOTO_BENCH_HIGHS_LOG=1、random_seed=種 (ENOMOTO_BENCH_HIGHS_OPT に足す)。ログ全体を残す。
- 1T、OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
HASH = {"A": "fa02a539c6", "B": "835b6167d0"}
WTS = {"A": Path(os.environ.get("WT_A") or MAIN.parent / "es_v033"), "B": Path(os.environ.get("WT_B") or MAIN.parent / "es_tip")}
for a, w in WTS.items():
    h = subprocess.run(["git", "-C", str(w), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
    if h != HASH[a]: sys.exit(f"{a} の作業木 {w} の版が {h} で {HASH[a]} でない")
    so = sorted((w / "python/enomoto_solver").glob("_core*.so"))
    if not so or so[0].read_bytes() != (w / "target/release/lib_core.so").read_bytes(): sys.exit(f"{a} の作業木 {w} の .so が build と違う")
WT = WTS["B"]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat noinc {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for p, solver, seed, tl, tag, extra in JOBS:
    if (tag, Path(p).stem if p.endswith(".mps") else p, seed, solver) in done: continue
    mps = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache")
    if p.endswith(".mps"): p = Path(p).stem
    env = dict(env0); WT = WTS[tag]; SRC = HASH[tag]; env["PYTHONPATH"] = str(WT / "python")
    if solver == "ours":
        env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    else:
        env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        env["ENOMOTO_BENCH_HIGHS_OPT"] = ",".join(filter(None, [f"random_seed={seed}", extra.pop("HIGHS_OPT", "")]))
    # 追加の環境変数の THREADS (2026-12-23、GZRx が足した): スレッド数 (既定 1)。ENOMOTO_MIP_THREADS にも入れる。ログの名前に _t<数> を付ける
    extra = dict(extra); th = str(extra.pop("THREADS", 1)); env["ENOMOTO_MIP_THREADS"] = th
    env.update(extra)
    t0 = time.time()
    try:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(tl), "--threads", th],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
        hwm = [0]
        def _watch(pid=pr.pid, h=hwm):
            while True:
                try: h[0] = max(h[0], next(int(l.split()[1]) for l in open(f"/proc/{pid}/status") if l.startswith("VmHWM")))
                except (OSError, StopIteration): return
                time.sleep(0.5)
        threading.Thread(target=_watch, daemon=True).start()
        out, errs = pr.communicate(timeout=tl * 1.5 + 120); rc = pr.returncode
    except subprocess.TimeoutExpired:
        pr.kill(); out, errs = pr.communicate(); rc = "timeout"
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": rc}
    dc = next((json.loads(l[9:]) for l in errs.splitlines() if l.startswith("DYNCOUNT {")), None)
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}{'' if th == '1' else '_t' + th}_{solver}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "solver": solver, "seed": seed, "tl": tl, "env": extra, "threads": int(th), "src": SRC, "max_rss_mb": round(hwm[0] / 1024), "result": res, "dyncount": dc, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, solver, res.get("status"), res.get("time"), res.get("bound"), flush=True)

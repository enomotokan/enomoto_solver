"""losers の残る負けの原因分け (HEAD5 12-25 21:27): python3 run.py → res.jsonl (続きから)。測るだけで、既定は変えない。
analysis/gapnow_20261223/run.py の写しに、スレッド数を足した形。下の (問題, スレッド数) を、今の先端 (作業木 WT_DIAG、既定 ../es_tip、版は BUILD) と
HiGHS 1.16.1 で、種 1・600 秒、同じ台で続けて回す。当方は ENOMOTO_MIP_LOG=1 のログ全体を ../losers_full/ に (コミットしない)、要る行だけを
logs/<問題>_<t1|t4>_ours.log.gz に、HiGHS はログ全体を logs/<問題>_<t1|t4>_highs.log.gz に残す。
以下は gapnow の run.py の説明:
gapnow の計測 (手順 2): python3 analysis/gapnow_20261223/run.py [一覧.json] → res_<一覧>.jsonl (続きから。既定 problems.json → res.jsonl)。
analysis/gapsplit_20261221/run.py の写し。一覧の問題を順に、今の既定 1T と HiGHS 1.16.1 (highspy) 1T で、種 1・600 秒、同じ台で続けて回す。
- 当方の版は作業木 WT_GAPNOW (既定 ../es_gapnow、版は cfg.BUILD) の python/ と計測のハーネス。印なしの既定 (ENOMOTO_ は種とログだけ)。
- OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。
- 当方は ENOMOTO_MIP_LOG=1 のログ全体を ../gapnow_full/ に (コミットしない)、要る行だけを logs/<問題>_ours.log.gz に残す。HiGHS はログ全体を残す。
- LIMIT 秒 (環境変数、既定 5000) を過ぎたら次の問題を始めずに終わる (2 時間以内ごとに push するため)。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]
BUILD = (D / "BUILD").read_text().strip()  # 版の完全なハッシュ (始める前に書く)
WT = Path(os.environ.get("WT_DIAG") or ROOT.parent / "es_tip")
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
SH = [("neos-4413714-turia", "1"), ("neos-4413714-turia", "4"), ("supportcase7", "4"), ("ex10", "4")]
OUT = D / "res.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True); FULL = ROOT.parent / "losers_full"; FULL.mkdir(exist_ok=True)
LIMIT = float(os.environ.get("LIMIT", "5000")); T0 = time.time()
sh = lambda *a: subprocess.run(a, capture_output=True, text=True).stdout.strip()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"))
# 版の確かめ
if sh("git", "-C", str(WT), "rev-parse", "HEAD") != BUILD: sys.exit("作業木の版が BUILD と違う")
if sh("git", "-C", str(WT), "status", "--porcelain", "-uno"): sys.exit("作業木に変更がある")
so = next((WT / "python/enomoto_solver").glob("_core*.so"))
if so.read_bytes() != (WT / "target/release/lib_core.so").read_bytes(): sys.exit(".so が target/release と違う")
v = subprocess.run([sys.executable, "-c", "import enomoto_solver as e, importlib.metadata as m; print(e.__file__, m.version('highspy'))"], capture_output=True, text=True, env=env0, cwd="/").stdout.split()
if not v or not v[0].startswith(str(WT / "python")) or v[1] != "1.16.1": sys.exit(f"読み込みが違う {v}")
if sh("pgrep", "-af", "run_miplib_benchmark.py --worker|cargo |rustc "): sys.exit("ほかの計測かビルドが走っている")
MARK = Path(sh("git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir")) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat losers diag\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")); BOOT = open("/proc/sys/kernel/random/boot_id").read().strip()[:8]
KEEP = re.compile(r"^(TRSTAT|MIP: +[0-9.]+s nodes|MIP: node diag|MIP: branching:|MIP: SHRINK|MIP: root|MIP: solve returned|MIP: restart|MIP: early restart|MIP: tree|MIP: pseudocost|MIP: reliab|MIP: dual proofs|MIP: adaptive node cuts|MIP: basis nb diag|MIP: presolve: rows|Presolve:|MIP: objective step|MIP: new incumbent|MIP: incumbent|MIP: dive|MIP: cut|MIP: CUT|CUTMIX|MIP: separation|MIP: finish|MIP: time|TIME|SUBFIX|MIP: WARNING)")
done = {(r["problem"], str(r["threads"]), r["solver"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") not in ("crash", "fetch_error")} if OUT.exists() else set()
for p, th in SH:
    if (p, th, "ours") in done and (p, th, "highs") in done: continue
    if time.time() - T0 > LIMIT: print("区切り", flush=True); break
    for a in range(5):
        try: mps = rb.fetch(p, ROOT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(20)  # noqa: BLE001
    else: print(p, "取得に失敗", err, flush=True); continue
    for solver in ("ours", "highs"):
        if (p, th, solver) in done: continue
        env = dict(env0)
        if solver == "ours": env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=th)  # sidebyside の run.py と同じくスレッド数も渡す
        else: env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        t0 = time.time(); fo, fe = FULL / f"{p}_t{th}_{solver}.out", FULL / f"{p}_t{th}_{solver}.err"
        with open(fo, "w") as o, open(fe, "w") as e:
            try: rc = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", "600", "--threads", th], env=env, stdout=o, stderr=e, cwd="/", timeout=1000).returncode
            except subprocess.TimeoutExpired: rc = "timeout"
        res = None
        for l in reversed(fo.read_text(errors="replace").splitlines()):
            if l.startswith("{"): res = json.loads(l); break
        if res is None: res = {"status": "killed" if rc == "timeout" else "crash", "rc": rc}
        with gzip.open(LOGS / f"{p}_t{th}_{solver}.log.gz", "wt") as f:
            if solver == "ours": f.writelines(l for l in open(fe, errors="replace") if KEEP.match(l))
            else: f.write(fo.read_text(errors="replace") + "\n" + fe.read_text(errors="replace"))
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "solver": solver, "seed": 1, "tl": 600, "threads": int(th), "src": BUILD[:10], "cpu": CPU, "boot": BOOT, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, "t" + th, solver, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), flush=True)
else: print("all-done", flush=True)

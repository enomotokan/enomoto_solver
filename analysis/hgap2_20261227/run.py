"""HGAP2 の計測: python3 run.py → res.jsonl (続きから)。analysis/gapnow_20261223/run.py の写しに並べ替え (q1) を足したもの。
- 一覧 problems.json (gapnow の 44 問 + 直ったとした 6 問) の各問題を、×1 (perm 0) と q1 (perm 1) で、
  当方 (作業木 /home/user/es_hg2、版は VERSION、印なしの既定) と HiGHS 1.16.1 (highspy) を 1T・種 1・300 秒で同じ台で続けて回す。
  先に回す側は問題ごと・並びごとに入れ替える。
- q1 は analysis/frac_20261226/permute_mps.py の種 1 (元のファイル名を保つので .miplib_cache/<名>__q1.mps と同じ)。/home/user/perm_mps/<名>_p1.mps に置く。
- OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。
- ログ全体は /home/user/hgap2_full/ (コミットしない)。要る行だけを logs/ に残す。LIMIT 秒 (既定 6000) を過ぎたら次を始めない。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
WT = Path("/home/user/es_hg2"); BUILD = (WT / "VERSION").read_text().strip()
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
SH = json.load(open(D / "problems.json")); OUT = D / "res.jsonl"; TL = 300
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True); FULL = Path("/home/user/hgap2_full"); FULL.mkdir(exist_ok=True)
PERM = Path("/home/user/perm_mps"); PERM.mkdir(exist_ok=True)
LIMIT = float(os.environ.get("LIMIT", "6000")); T0 = time.time()
sh = lambda *a: subprocess.run(a, capture_output=True, text=True).stdout.strip()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"))
v = subprocess.run([sys.executable, "-c", "import enomoto_solver as e, importlib.metadata as m; print(e.__file__, m.version('highspy'))"], capture_output=True, text=True, env=env0, cwd="/").stdout.split()
if not v or not v[0].startswith(str(WT / "python")) or v[1] != "1.16.1": sys.exit(f"読み込みが違う {v}")
if sh("pgrep", "-af", "run_miplib_benchmark.py --worker|cargo |rustc "): sys.exit("ほかの計測かビルドが走っている")
MARK = Path(sh("git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir")) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat hgap2\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")); BOOT = open("/proc/sys/kernel/random/boot_id").read().strip()[:8]
KEEP = re.compile(r"^(TRSTAT|MIP: +[0-9.]+s nodes|MIP: node diag|MIP: branching:|MIP: root|MIP: solve returned|MIP: restart|MIP: early restart|MIP: tree|MIP: dual proofs|MIP: presolve: rows|Presolve:|MIP: new incumbent|MIP: incumbent|MIP: cut|MIP: CUT|CUTMIX|MIP: separation|MIP: finish|MIP: time|TIME|SUBFIX|MIP: TICKS|MIP: WARNING)")
done = {(r["problem"], r["perm"], r["solver"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") not in ("crash", "fetch_error")} if OUT.exists() else set()
def permuted(p, mps):
    dst = PERM / f"{p}_p1.mps"
    if not dst.exists():
        src = mps
        if str(mps).endswith(".gz"):
            (PERM / "tmp").mkdir(exist_ok=True); src = PERM / "tmp" / Path(str(mps)[:-3]).name
            with gzip.open(mps, "rt") as a, open(src, "w") as b: b.writelines(a)
        subprocess.run([sys.executable, "-I", str(ROOT / "analysis/frac_20261226/permute_mps.py"), str(src), str(dst), "1"], check=True)
        if src != mps: src.unlink()
    return dst
i = -1
for p in SH:
  for perm in (0, 1):
    i += 1
    order = ("ours", "highs") if i % 2 == 0 else ("highs", "ours")
    if all((p, perm, s) in done for s in order): continue
    if time.time() - T0 > LIMIT: print("区切り", flush=True); sys.exit(0)
    for a in range(5):
        try: mps = rb.fetch(p, ROOT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(20)  # noqa: BLE001
    else: print(p, "取得に失敗", err, flush=True); continue
    if perm: mps = permuted(p, mps)
    for solver in order:
        if (p, perm, solver) in done: continue
        env = dict(env0)
        if solver == "ours": env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
        else: env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        tag = f"{p}_p{perm}_{solver}"; t0 = time.time(); fo, fe = FULL / f"{tag}.out", FULL / f"{tag}.err"
        with open(fo, "w") as o, open(fe, "w") as e:
            try: rc = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(TL), "--threads", "1"], env=env, stdout=o, stderr=e, cwd="/", timeout=TL + 400).returncode
            except subprocess.TimeoutExpired: rc = "timeout"
        res = None
        for l in reversed(fo.read_text(errors="replace").splitlines()):
            if l.startswith("{"): res = json.loads(l); break
        if res is None: res = {"status": "killed" if rc == "timeout" else "crash", "rc": rc}
        with gzip.open(LOGS / f"{tag}.log.gz", "wt") as f:
            if solver == "ours": f.writelines(l for l in open(fe, errors="replace") if KEEP.match(l))
            else: f.write(fo.read_text(errors="replace") + "\n" + fe.read_text(errors="replace"))
        res.pop("trace", None)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "perm": perm, "solver": solver, "seed": 1, "tl": TL, "threads": 1, "src": BUILD, "cpu": CPU, "boot": BOOT, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, perm, solver, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), flush=True)
print("all-done", flush=True)

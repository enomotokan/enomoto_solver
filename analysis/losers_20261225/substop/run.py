"""試作 ENOMOTO_MIP_SUBSTOP の計測: python3 run.py 一覧.json [出力.jsonl] → 既定 res.jsonl (続きから)。
一覧は [[問題, スレッド数, 種, 腕 (, 上限秒)], ...] (上限秒を書かなければ 600)。腕は ARMS の名前 (def = 既定、ss = ENOMOTO_MIP_SUBSTOP=1)。
当方の版はこの作業木 (版は BUILD) の python/。OPENBLAS_NUM_THREADS=1・drop_caches なし。計測中の印 <git dir>/measuring を置く。
ログは要る行だけを logs/<問題>_t<スレッド>_s<種>_<腕>.log.gz に残す (全体は ../../../../losers_full/errens/)。
LIMIT 秒 (環境変数、既定 6000) を過ぎたら次を始めない。"""
import atexit, gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]
BUILD = (D / "BUILD").read_text().strip()
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ARMS = {"def": {}, "ss": {"ENOMOTO_MIP_SUBSTOP": "1"}, "ssb": {"ENOMOTO_MIP_SUBSTOP": "b"}, "ssv": {"ENOMOTO_MIP_SUBSTOP": "1", "ENOMOTO_MIP_SUBMIP_VERBOSE": "1"}, "shb": {"ENOMOTO_MIP_RR2FIX": "Shb"}, "ssf": {"ENOMOTO_MIP_SUBSTOP": "1f"}, "ssf_shb": {"ENOMOTO_MIP_SUBSTOP": "1f", "ENOMOTO_MIP_RR2FIX": "Shb"}, "ssfg": {"ENOMOTO_MIP_SUBSTOP": "1fg"}, "ssfcng": {"ENOMOTO_MIP_SUBSTOP": "1fcng"}, "ssfgt": {"ENOMOTO_MIP_SUBSTOP": "1fgt"}, "ssfcngt": {"ENOMOTO_MIP_SUBSTOP": "1fcngt"}, "ssfgt_shb": {"ENOMOTO_MIP_SUBSTOP": "1fgt", "ENOMOTO_MIP_RR2FIX": "Shb"}, "ssfcmngt": {"ENOMOTO_MIP_SUBSTOP": "1fcmngt"}, "sr": {"ENOMOTO_MIP_SUBRETRY": "1"}, "ssby": {"ENOMOTO_MIP_SUBSTOP": "by"}}
JOBS = json.load(open(sys.argv[1])); OUT = D / (sys.argv[2] if len(sys.argv) > 2 else "res.jsonl")
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True); FULL = ROOT.parent / "losers_full" / "substop"; FULL.mkdir(parents=True, exist_ok=True)
LIMIT = float(os.environ.get("LIMIT", "6000")); T0 = time.time()
sh = lambda *a: subprocess.run(a, capture_output=True, text=True).stdout.strip()
if sh("git", "-C", str(ROOT), "rev-parse", "HEAD") != BUILD and not os.environ.get("ALLOW_HEAD"): sys.exit("作業木の版が BUILD と違う")
so = next((ROOT / "python/enomoto_solver").glob("_core*.so"))
if so.read_bytes() != (ROOT / "target/release/lib_core.so").read_bytes(): sys.exit(".so が target/release と違う")
MARK = Path(sh("git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir")) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat FVQq substop {sys.argv[1]}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
KEEP = re.compile(r"^(MIP: SUBSTOP|MIP:   SUBFIX|MIP:   sub-MIP:|MIP:   parallel sub-MIP|MIP: early restart|MIP: restart|MIP: new incumbent|MIP: root heuristic|MIP: solve returned|MIP: root LP [0-9-]|MIP: cut loop done|MIP: ROOTRESTART2|MIP: ROOTPAR2|MIP: SUBCAP B|MIP: +[0-9.]+s nodes)")
done = {(r["problem"], r["threads"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
for job in JOBS:
    p, th, seed, arm = job[:4]; tl = job[4] if len(job) > 4 else 600
    if (p, th, seed, arm) in done: continue
    if time.time() - T0 > LIMIT: print("区切り", flush=True); break
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(ROOT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS=str(th), **ARMS[arm])
    tag = f"{p}_t{th}_s{seed}_{arm}" + (f"_tl{tl}" if tl != 600 else "") + os.environ.get("TAG", ""); fo, fe = FULL / f"{tag}.out", FULL / f"{tag}.err"
    t0 = time.time()
    with open(fo, "w") as o, open(fe, "w") as e:
        try: rc = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)], env=env, stdout=o, stderr=e, cwd="/", timeout=1000).returncode
        except subprocess.TimeoutExpired: rc = "timeout"
    res = next((json.loads(l) for l in reversed(fo.read_text(errors="replace").splitlines()) if l.startswith("{")), None) or {"status": "killed" if rc == "timeout" else "crash", "rc": rc}
    with gzip.open(LOGS / f"{tag}.log.gz", "wt") as f:
        f.writelines(l for l in open(fe, errors="replace") if KEEP.match(l))
    nerr = sum(1 for l in open(fe, errors="replace") if l.startswith("MIP: SUBSTOP: stopping"))
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "seed": seed, "arm": arm, "tl": tl, "src": BUILD[:10], "cpu": CPU, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "substop_stops": nerr, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, res.get("status"), res.get("time") and round(res["time"], 1), "SUBSTOP", nerr, flush=True)

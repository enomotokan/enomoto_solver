"""gapnow の診断: python3 analysis/gapnow_20261223/diag.py → res_diag.jsonl (続きから)。run.py と同じ版・同じ台・1T・種 1。
残りの負けの原因の仮説を、既存のスイッチの入り切りで確かめる短い計測 (直しの試作ではない)。ログ全体は ../gapnow_diag/ (コミットしない)。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
BUILD = (D / "BUILD").read_text().strip()
WT = Path(os.environ.get("WT_GAPNOW") or ROOT.parent / "es_gapnow")
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
# 腕 = 既存のスイッチだけ (コードは変えない)。cut: 根のカットの種類、dep: サブ MIP の入れ子の深さ、root: 前処理の時間の止め方
Z = {"ENOMOTO_MIP_NO_ZEROHALF": "0"}; S = {"ENOMOTO_MIP_SCIPAGG": "1"}
DEP = {"ENOMOTO_MIP_RENS_MAX_DEPTH": "1000", "ENOMOTO_T_MIP_SUBMIP_RENS_DEPTH": "12"}
CUT = {"def": {}, "zh": Z, "sa": S, "zhsa": {**Z, **S}}
JOBS = [("neos-807639", 600, {"def": {}, "prgrow0": {"ENOMOTO_MIP_PRGROW": "0"}}),
        ("neos-4359986-taipa", 600, {"def": {}, "fj05": {"ENOMOTO_T_MIP_PRE1T_FJ_MAX": "0.5"}}),
        ("maritime-jg3d9", 600, {"def": {}, "prbext0": {"ENOMOTO_MIP_PRBEXT": "0"}})]
JOBS += [(p, 120, {**CUT, "dep": DEP} if p in ("neos-595904", "neos-633273") else CUT) for p in ("neos-595904", "neos-633273", "berlin", "brasil", "neos2", "neos-5051588-culgoa", "comp08-2idx")]
JOBS += [(p, tl, {"def": {}, "dep": DEP}) for p, tl in (("neos-738098", 240), ("neos-555424", 120), ("neos-3118745-obra", 120), ("neos6", 150), ("uccase8", 120), ("nursesched-sprint-late03", 150))]
# 分離器ごとの候補の数 (界の足りない問題で、どの種類のカットが枯れるか)
JOBS += [(p, 40, {"sep": {"ENOMOTO_MIP_SEPSTAT": "1"}, "sepzh": {"ENOMOTO_MIP_SEPSTAT": "1", **Z}}) for p in ("neos-595904", "neos-633273", "berlin", "brasil")]
# カットの選び方の見比べ (cut selection probe): 予算を時間の上限の 5% → 1% に (pf1)、勝った側の続きから始める (resume)
JOBS += [(p, 600, {"def2": {}, "pf1": {"ENOMOTO_T_MIP_CUTSEL_PROBE_TIME_FRAC": "0.01"}, "resume": {"ENOMOTO_MIP_CUTSEL_PROBE_RESUME": "1"}})
         for p in ("nursesched-sprint-hidden09", "nursesched-sprint-late03", "neos-820879", "neos-4359986-taipa", "nursesched-medium04")]
OUT = D / "res_diag.jsonl"  # 名前は summ.py の読み込みから外す
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True); FULL = ROOT.parent / "gapnow_diag"; FULL.mkdir(exist_ok=True)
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
MARK.write_text(f"pid {os.getpid()}\nwhat gapnow diag\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")); BOOT = open("/proc/sys/kernel/random/boot_id").read().strip()[:8]
KEEP = re.compile(r"^(TRSTAT|MIP: +[0-9.]+s nodes|MIP: node diag|MIP: branching:|MIP: SHRINK|MIP: root|MIP: solve returned|MIP: restart|MIP: early restart|MIP: tree|MIP: pseudocost|MIP: reliab|MIP: dual proofs|MIP: adaptive node cuts|MIP: basis nb diag|MIP: presolve: rows|Presolve:|MIP: objective step|MIP: new incumbent|MIP: incumbent|MIP: dive|MIP: cut|MIP: CUT|CUTMIX|SEPSTAT|MIP: SEPSTAT|MIP: separation|MIP: finish|MIP: time|TIME|SUBFIX|MIP: WARNING)")
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
for p, tl, arms in JOBS:
    if all((p, a) in done for a in arms): continue
    if time.time() - T0 > LIMIT: print("区切り", flush=True); break
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for arm, ex in arms.items():
        if (p, arm) in done: continue
        env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", **ex)
        fo, fe = FULL / f"{p}_{arm}.out", FULL / f"{p}_{arm}.err"
        with open(fo, "w") as o, open(fe, "w") as e:
            rc = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"], env=env, stdout=o, stderr=e, cwd="/", timeout=tl + 400).returncode
        res = next((json.loads(l) for l in reversed(fo.read_text(errors="replace").splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc})
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": arm, "env": ex, "tl": tl, "seed": 1, "src": BUILD[:10], "cpu": CPU, "boot": BOOT, "result": res, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, arm, res.get("status"), res.get("objective"), "根の界", res.get("root_bound"), "界", res.get("bound"), round(res.get("time") or 0, 1), flush=True)
else: print("all-done", flush=True)

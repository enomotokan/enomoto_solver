"""new (2dcb52acbb) で遅かった問題で、既定 3 件のどれが効いているかを切り分ける (HEAD5 の依頼 2026-12-23、JCST)。
使い方: python3 run_abl.py <new の作業木> <種> <問題> [問題 ...] [--arms new,xCL]
- --arms で回す腕を絞る (2026-12-23 HEAD5 の依頼で、qiu の new・xCL を種 3〜5 で足した)。
- 腕: new (旗なし)、xRK (ENOMOTO_MIP_ROWKEEP=0)、xDET (ENOMOTO_MIP_DET1T=onilkWP)、xCL (ENOMOTO_MIP_CLAUSELEN=0)。new から 1 つずつ外す。
- 1T・300 秒、同じ問題の 4 腕を続けて回す。出力は res_abl_s<種>_JCST.jsonl、ログは logs_abl/<問題>_s<種>_t1_<腕>.log.gz。
- ほかは run_vers.py と同じ (ENOMOTO_MIP_LOG=1、計測中の印、drop_caches はしない)。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
WT = Path(sys.argv[1]).resolve()
SEED = int(sys.argv[2])
ARMSEL = None
if "--arms" in sys.argv:
    i = sys.argv.index("--arms"); ARMSEL = sys.argv[i + 1].split(","); del sys.argv[i:i + 2]
PROBS_ARG = sys.argv[3:]
VERS = {"new": WT}
OUT = D / f"res_abl_s{SEED}_JCST.jsonl"
PART = f"abl s{SEED}"
LOGS = D / "logs_abl"; LOGS.mkdir(exist_ok=True)
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
import probs  # noqa: E402
PROBS = PROBS_ARG
assert PROBS and all(p in probs.PROBS for p in PROBS), PROBS
ARMS = {"new": {}, "xRK": {"ENOMOTO_MIP_ROWKEEP": "0"}, "xDET": {"ENOMOTO_MIP_DET1T": "onilkWP"}, "xCL": {"ENOMOTO_MIP_CLAUSELEN": "0"}}
if ARMSEL: ARMS = {a: ARMS[a] for a in ARMSEL}
TL = 300
CACHE = MAIN / ".miplib_cache"
COMMITS = {}
for v, w in VERS.items():
    COMMITS[v] = subprocess.run(["git", "-C", str(w), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(w), "status", "--porcelain", "--", "src", "python", "Cargo.toml", "Cargo.lock"], capture_output=True, text=True).stdout.strip()
    assert not dirty, f"版の作業木 {w} に未コミットの変更: {dirty}"
commit = COMMITS
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARKS = {GITDIR / "measuring"} | {Path(subprocess.run(["git", "-C", str(w), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring" for w in VERS.values()}
for m in MARKS:
    m.write_text(f"pid {os.getpid()}\nwhat newdef {PART} (JCST)\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    for m in MARKS:
        try:
            if m.exists() and m.read_text().startswith(f"pid {os.getpid()}\n"): m.unlink()
        except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
print("版", commit, "作業木", WT, "残り", sum((p, a) not in done for p in PROBS for a in ARMS), flush=True)
RE_T = re.compile(r"^\[\s*([0-9.]+)\] ")
RE_IMPL = re.compile(r"PRELCG P: probing by the LCG engine: .*?, (\d+) implied bounds")
RE_VB = re.compile(r"MIP: VB_IMPL: (\d+) variable bounds from (\d+) probing implications")
RE_SPR = re.compile(r"SEPPROF (.+?) rounds (\d+) \(ms/round\)")
RE_IB = re.compile(r" implbd ([0-9.]+)/([0-9.]+) \(face ([0-9.]+)/([0-9.]+)")

for p in PROBS:
    for arm in ARMS:
        if (p, arm) in done:
            continue
        mps = rb.fetch(p, CACHE)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_LOG="1", **ARMS[arm])
        t0 = time.time()
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                              cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        pre = None; impl = []; vb = []; spr = []; tag = None; rounds = None
        with gzip.open(LOGS / f"{p}_s{SEED}_t1_{arm}.log.gz", "wt") as f:
            for l in pr.stderr:
                el = time.time() - t0
                f.write(f"[{el:8.2f}] {l}")
                if pre is None and l.startswith("MIP: solving the root LP"): pre = round(el, 2)
                m = RE_IMPL.search(l)
                if m: impl.append(int(m.group(1)))
                m = RE_VB.search(l)
                if m: vb.append([int(m.group(1)), int(m.group(2))])
                m = RE_SPR.match(l)
                if m: tag, rounds = m.group(1), int(m.group(2))
                if "cands/chosen per round:" in l and l.startswith("SEPPROF"):
                    m = RE_IB.search(l)
                    spr.append({"tag": tag, "rounds": rounds, "implbd": [float(x) for x in m.groups()] if m else None})
        out = pr.stdout.read(); pr.wait()
        js = [l for l in out.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": pr.returncode}
        res.pop("x", None); res.pop("trace", None)
        row = {"problem": p, "arm": arm, "seed": SEED, "threads": 1, "tl": TL, "commit": COMMITS["new"], "cpu": CPU, "result": res, "presolve_s": pre,
               "implied": impl, "vb_impl": vb, "sepprof": spr, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        with open(OUT, "a") as fo:
            fo.write(json.dumps(row) + "\n")
        print(p, arm, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), pre, impl[-1:] if impl else None, vb, flush=True)
print("all-done")

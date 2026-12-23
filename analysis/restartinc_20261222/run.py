"""restartinc の計測: 試作 ENOMOTO_MIP_RSTINC (再スタートの後の求解で、前の暫定解が前処理の後の問題で外れたら FJ で直して開始解にする) を既定と並べる。
python3 run.py <分担 K> <分担の数 N> <台の名> → res_<K>_<台>.jsonl・logs/<問題>_s<種>_t<スレッド>_<腕>.log.gz (行頭に始めからの秒)。
handoff.json ({"問題|種|スレッド": "台の名"}) にほかの台の名で載っている組は回さない (回す前に毎回読み直す)。python3 run.py hand <台の名> はその台に渡した組だけ。

- 問題: rstnofj_20261222 の既定の 1T の記録で、再スタートの後に前の暫定解が前処理の後の問題で外れた問題 (count.py で数えた 8 問)。種 1〜3、1T、600 秒。
  同じ (問題, 種, スレッド) の 2 本 (def → rinc) は同じ台で続けて回す。仕事は (問題, 種, スレッド) の組を K, K+N, ... と分ける。
- 記録の数: restarts (再スタートの回)、drops (前の暫定解を捨てた回)、rinc_used / rinc_dropped (RSTINC で直して使った回 / 直せず捨てた回)。
- 1T は OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
HAND = sys.argv[1] == "hand"
ONLY = sys.argv[1] == "only"  # python3 run.py only <札> <台> <問題> [<種>...]: その問題だけ (既定は種 1〜3) → res_only_<札>_<台>.jsonl・logs_<札>/
if ONLY:
    K, N, HOST, WHICH = f"only_{sys.argv[2]}", 1, sys.argv[3], "all"
elif HAND:
    K, N, HOST, WHICH = "hand", 1, sys.argv[2], "all"
else:
    K, N, HOST = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    WHICH = sys.argv[4] if len(sys.argv) > 4 else "all"
HF = Path(__file__).resolve().parent / "handoff.json"


def owner(p, seed, t):
    try: return json.load(open(HF)).get(f"{p}|{seed}|{t}")
    except (OSError, ValueError): return None
PROBS = ["tr12-30", "neos-4954672-berkel", "drayage-25-23", "rococoC10-001000", "sct2", "csched008", "neos-4413714-turia", "ic97_potential"]
ARMS = {"def": {}, "rinc": {"ENOMOTO_MIP_RSTINC": "1"}}
tasks = [(p, seed, 1, False) for seed in (1, 2, 3) for p in PROBS]
tasks = [(sys.argv[4], int(sd), 1, False) for sd in (sys.argv[5:] or ["1", "2", "3"])] if ONLY else [x for x in tasks if owner(x[0], x[1], x[2]) == HOST] if HAND else tasks[K::N]
OUT = D / f"res_{K}_{HOST}.jsonl"; LOGS = D / (f"logs_{sys.argv[2]}" if ONLY else "logs"); LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["seed"], r["threads"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat restartinc {K}/{N}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else WT / ".miplib_cache"


def run(p, seed, t, arm):
    mps = rb.fetch(p, CACHE)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), PYTHONPATH=str(WT / "python"), **ARMS[arm])
    if t == 1: env["OPENBLAS_NUM_THREADS"] = "1"
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", str(t)],
                          cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    nrst = 0
    cnt = {"drops": 0, "rinc_used": 0, "rinc_dropped": 0}
    with gzip.open(LOGS / f"{p}_s{seed}_t{t}_{arm}.log.gz", "wt") as f:
        for l in pr.stderr:
            f.write(f"[{time.time() - t0:8.2f}] {l}")
            if l.startswith("MIP: restart ") and " (" in l and "newly fixed" in l: nrst += 1
            if nrst and l.startswith("MIP: the start solution is not feasible in the presolved problem; dropped"): cnt["drops"] += 1
            if l.startswith("MIP: RSTINC: "): cnt["rinc_used" if l.rstrip().endswith("used as the start solution") else "rinc_dropped"] += 1
    out = pr.stdout.read(); pr.wait()
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": pr.returncode}
    return res, nrst, cnt, round(time.time() - t0, 1)


def put(p, seed, t, arm, res, nrst, cnt, wall):
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "seed": seed, "threads": t, "arm": arm, "tl": 600, "src": SRC, "host": HOST, "cpu": CPU, "result": res,
                            "restarts": nrst, **cnt, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, seed, t, arm, res.get("status"), res.get("time"), res.get("nodes"), res.get("objective"), nrst, cnt, flush=True)


for p, seed, t, same in tasks:
    if not HAND and not ONLY and owner(p, seed, t) not in (None, HOST):
        continue
    for arm in ("def", "rinc"):
        if (p, seed, t, arm) in done:
            continue
        res, nrst, cnt, wall = run(p, seed, t, arm)
        put(p, seed, t, arm, res, nrst, cnt, wall)
print("all-done")

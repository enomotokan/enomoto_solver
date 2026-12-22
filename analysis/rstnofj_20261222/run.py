"""rstnofj の計測: 試作 ENOMOTO_MIP_RSTNOFJ (再スタートの後の回で暫定解があれば根の LP の前の FJ を回さない) を既定と並べる。
python3 run.py <分担 K> <分担の数 N> <台の名> [t1|t4|same] → res_<K>_<台>.jsonl・logs/<問題>_s<種>_t<スレッド>_<腕>.log.gz (行頭に始めからの秒)。
python3 run.py hand <台の名> → handoff.json でその台に渡した (問題, 種, スレッド) だけを回す → res_hand_<台>.jsonl。
handoff.json ({"問題|種|スレッド": "台の名"}) にほかの台の名で載っている組は、分担 K の台では回さない (回す前に毎回読み直す)。

- 問題: restartredo_20261222 で再スタートした問題 (gapsplit の 21 問と P58 の 13 問、重なりを除いて 29 問)。種 1〜3、1T と 4T、600 秒。
  同じ (問題, 種, スレッド) の 2 本 (def → rsnf) は同じ台で続けて回す。仕事は (問題, 種, スレッド) の組を K, K+N, ... と分ける。
- def のログに再スタートが 1 回もなければ、rsnf は回さず「skip_norestart」と記録する (スイッチは再スタートの後でしか働かない)。
- `same`: 再スタートしない問題で動きが同じかを、1T・種 1 のノード数で見る (SAME の 5 問、両腕とも回す)。
- 1T は OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
HAND = sys.argv[1] == "hand"
if HAND:
    K, N, HOST, WHICH = "hand", 1, sys.argv[2], "all"
else:
    K, N, HOST = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    WHICH = sys.argv[4] if len(sys.argv) > 4 else "all"
HF = Path(__file__).resolve().parent / "handoff.json"


def owner(p, seed, t):
    try: return json.load(open(HF)).get(f"{p}|{seed}|{t}")
    except (OSError, ValueError): return None
RR = WT / "analysis/restartredo_20261222"
gs = [o["problem"] for o in json.load(open(RR / "count_gapsplit.json")) if o["shrink_max"] > 0]
p58 = sorted({p for p, o in json.load(open(RR / "parse_p58.json")).items() if len(o["passes"]) > 1})
PROBS = list(dict.fromkeys(gs + p58))
SAME = ["10teams", "air03", "mzzv42z", "pk1", "rout"]
ARMS = {"def": {}, "rsnf": {"ENOMOTO_MIP_RSTNOFJ": "1"}}
tasks = []
if WHICH in ("all", "t1", "t4"):
    for t in ([1] if WHICH == "t1" else [4] if WHICH == "t4" else [1, 4]):
        for seed in (1, 2, 3):
            for p in PROBS:
                tasks.append((p, seed, t, False))
if WHICH in ("all", "same"):
    for p in SAME:
        tasks.append((p, 1, 1, True))
tasks = [x for x in tasks if owner(x[0], x[1], x[2]) == HOST] if HAND else tasks[K::N]
OUT = D / f"res_{K}_{HOST}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["seed"], r["threads"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat rstnofj {K}/{N}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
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
    nrst = nskip = 0
    with gzip.open(LOGS / f"{p}_s{seed}_t{t}_{arm}.log.gz", "wt") as f:
        for l in pr.stderr:
            f.write(f"[{time.time() - t0:8.2f}] {l}")
            if l.startswith("MIP: restart ") and " (" in l and "newly fixed" in l: nrst += 1
            if l.startswith("MIP: RSTNOFJ: feasibility jump skipped"): nskip += 1
    out = pr.stdout.read(); pr.wait()
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": pr.returncode}
    return res, nrst, nskip, round(time.time() - t0, 1)


def put(p, seed, t, arm, res, nrst, nskip, wall):
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "seed": seed, "threads": t, "arm": arm, "tl": 600, "src": SRC, "host": HOST, "cpu": CPU, "result": res,
                            "restarts": nrst, "fj_skipped": nskip, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, seed, t, arm, res.get("status"), res.get("time"), res.get("nodes"), nrst, nskip, flush=True)


for p, seed, t, same in tasks:
    if not HAND and owner(p, seed, t) not in (None, HOST):
        continue
    nrst_def = None
    for arm in ("def", "rsnf"):
        if (p, seed, t, arm) in done:
            continue
        if arm == "rsnf" and not same:
            if nrst_def is None:
                prev = [r for r in map(json.loads, open(OUT)) if (r["problem"], r["seed"], r["threads"], r["arm"]) == (p, seed, t, "def")]
                nrst_def = prev[-1]["restarts"] if prev else None
            if nrst_def == 0:
                put(p, seed, t, arm, {"status": "skip_norestart"}, 0, 0, 0.0); continue
        res, nrst, nskip, wall = run(p, seed, t, arm)
        if arm == "def": nrst_def = nrst
        put(p, seed, t, arm, res, nrst, nskip, wall)
print("all-done")

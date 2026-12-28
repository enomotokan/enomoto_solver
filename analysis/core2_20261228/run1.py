"""段 1 の測り直し: 当方 (先端の既定) と CP-SAT (4 ワーカー) を、問題ごとに同じ台で続けて直列に流す。
python run1.py 結果.jsonl 種 問題...   (順は問題ごとに入れ替える。途中から再開できる)
計測の間は <git dir>/measuring を置き、push_checked.sh の push・ビルドを止める。求解は cpsatgap_20261211/worker.py と同じ呼び方。
CP-SAT は `#Bound` の行 (秒・下界・部品名) も、当方は ENOMOTO_MIP_LOG=1 の stderr も logs/ に残す (コミットしない)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(D.parent / "cpsatgap_20261211"))
import worker  # noqa: E402
OUT, seed, probs = D / sys.argv[1], int(sys.argv[2]), sys.argv[3:]
TL, TH = 600.0, 4
os.environ["OPENBLAS_NUM_THREADS"] = "1"
L = D / "logs"; L.mkdir(exist_ok=True)
rev = subprocess.run(["git", "rev-parse", "--short=10", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
mark = Path(subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=WT, capture_output=True, text=True).stdout.strip()) / "measuring"
done = {(r["problem"], r["solver"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()


def bounds(txt):
    """`#Bound 秒 best:値 next:[下,上] 部品名 (...)` → [秒, 下, 上, 部品名]"""
    r = []
    for l in txt.splitlines():
        m = re.match(r"#Bound\s+([0-9.]+)s\s+best:(\S+)\s+next:\[([^,\]]*),?([^\]]*)\]\s+(\S+)", l)
        if m:
            r.append([float(m[1]), m[3], m[4], m[5]])
    return r


def ours(mps, tag):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=str(TH), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_LOG="1")
    p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL),
                        "--threads", str(TH)], cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
    with gzip.open(L / f"ours_{tag}.log.gz", "wt") as f:
        f.write(p.stdout + "\n" + p.stderr)
    r = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    tr = [[float(a) for a in l.split()[1:3]] for l in p.stderr.splitlines() if l.startswith("MIP-INC ")]
    return {k: r.get(k) for k in ("status", "objective", "bound", "time", "nodes", "first_solution_time")} | {"trace": tr}


def cpsat(mps, tag):
    r = worker.cpsat(str(mps), TL, TH, seed)
    src = D.parent / "cpsatgap_20261211/logs" / f"{Path(mps).stem}_s{seed}.log.gz"
    if src.exists():
        src.replace(L / f"cpsat_{tag}.log.gz")
        r["bounds"] = bounds(gzip.open(L / f"cpsat_{tag}.log.gz", "rt").read())
    return r


mark.write_text(f"pid {os.getpid()}\nwhat core2 の段 1 (run1.py)\n")
try:
    for i, p in enumerate(probs):
        for s in (("ours", "cpsat") if (i + seed) % 2 else ("cpsat", "ours")):
            if (p, s, seed) in done:
                continue
            t0 = time.time()
            try:
                r = (ours if s == "ours" else cpsat)(WT / ".miplib_cache" / f"{p}.mps", f"{p}_s{seed}")
            except Exception as e:  # noqa: BLE001
                r = {"status": "crash", "error": repr(e)[:300]}
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "solver": s, "threads": TH, "seed": seed, "tl": TL, "rev": rev, "at": time.strftime("%H:%M:%S"),
                                    "wall": round(time.time() - t0, 1), "result": r}) + "\n")
            print(p, s, r.get("status"), r.get("objective"), r.get("bound"), r.get("time"), flush=True)
finally:
    mark.unlink(missing_ok=True)

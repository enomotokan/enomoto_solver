"""公開版 0.3.8 と先端の速さの比べ。python3 run.py <段 4t_x1|4t_q1|1t_x1|1t_q1> [新しい組を始める上限の秒 (既定 6000)]
同じ (問題, 並び) の 2 つの腕を続けて直列に流し、先の腕を組ごとに入れ替える。続きから回る。測る台本は 2 つの腕とも先端の run_miplib_benchmark.py で、
読むソルバーだけを PYTHONPATH で替える。ENOMOTO_ の環境変数はスレッド数・種・ログだけ (どちらの版も既定のまま)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; TIP = Path("/home/user/es_tip"); WT = {"v038": Path("/home/user/es_038"), "tip": TIP}
STAGE = sys.argv[1]; LIM = float(sys.argv[2]) if len(sys.argv) > 2 else 6000; T, Q = STAGE.split("_"); T = T[0]; TL = 300
OUT = D / f"res_{STAGE}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
P = json.load(open(D / "problems.json"))
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = Path(subprocess.run(["git", "-C", str(M), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat pub038 {STAGE}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink()); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
SRC = {a: subprocess.run(["git", "-C", str(w), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip() for a, w in WT.items()}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=T)
RSS = "import subprocess,sys,resource;r=subprocess.run(sys.argv[1:]).returncode;print('MAXRSS_KB',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,file=sys.stderr);sys.exit(r if r>=0 else 128-r)"
t_all = time.time()
for i, p in enumerate(P):
    arms = ["v038", "tip"] if i % 2 == 0 else ["tip", "v038"]
    if all((p, a) in done for a in arms): continue
    if time.time() - t_all > LIM: print("時間の区切り。続きから回す", flush=True); sys.exit(3)
    if any((p, a) in done for a in arms): sys.exit(f"{p} の組が片方だけ。控えに移してから流す")
    rows = []
    for k, a in enumerate(arms):
        f = p if Q == "x1" else f"{p}__{Q}"; t0 = time.time()
        try:
            r = subprocess.run([sys.executable, "-c", RSS, sys.executable, str(TIP / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{f}.mps"), "--time-limit", str(TL), "--threads", T], env=dict(env0, PYTHONPATH=str(WT[a] / "python")), cwd="/", capture_output=True, text=True, errors="replace", timeout=TL * 3 + 300)
            js = [l for l in r.stdout.splitlines() if l.startswith("{")]; err = r.stderr; res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
        except subprocess.TimeoutExpired as e: res = {"status": "hang"}; err = (e.stderr or b"").decode(errors="replace")
        rss = [int(l.split()[1]) for l in err.splitlines() if l.startswith("MAXRSS_KB ")]
        with gzip.open(LOGS / f"{STAGE}_{a}_{p}.log.gz", "wt") as g: g.write(err)
        rows.append({"problem": p, "order": Q, "arm": a, "first": k == 0, "threads": int(T), "tl": TL, "src": SRC[a], "wall": round(time.time() - t0, 1), "rss_kb": rss[-1] if rss else None, "result": res})
        print(time.strftime("%H:%M:%S"), STAGE, a, p, res.get("status"), res.get("nodes"), res.get("time"), flush=True)
    with open(OUT, "a") as g: g.writelines(json.dumps(r) + "\n" for r in rows)  # 2 つの腕がそろってから書く
print("全部済み", flush=True)

"""python3 run.py <1t|4t> [出力の名前] [環境変数=値 ...]: 0.3.8 と先端を同じ (問題, 並び, 種) で続けて直列に流す。続きから回る。
環境変数を付けると先端の腕だけに足す (原因の切り分け用。そのときは ONLY=問題 で問題を絞り、0.3.8 は流さない)。"""
import atexit, gzip, hashlib, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; WT = {"v038": Path("/home/user/es_038"), "tip": Path("/home/user/es_tip")}
ST = sys.argv[1]; NAME = sys.argv[2] if len(sys.argv) > 2 else ST; EX = dict(a.split("=", 1) for a in sys.argv[3:]); T = ST[0]; TL = 300
ONLY = os.environ.get("ONLY", "").split(",") if os.environ.get("ONLY") else None
OUT = D / f"res_{NAME}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
Q9 = ["x1"] + [f"q{i}" for i in range(1, 9)]
JOBS = [(p, q, 1) for q in Q9 for p in ("10teams", "rout", "mas76", "roll3000")] if ST == "1t" else [("10teams", q, s) for s in (1, 2, 3) for q in Q9[:5]]
if ONLY: JOBS = [j for j in JOBS if j[0] in ONLY]
ARMS = ["tip"] if EX else ["v038", "tip"]
done = {(r["problem"], r["order"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = Path(subprocess.run(["git", "-C", str(M), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat regress4 {NAME}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink()); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
SO = {a: next((w / "python").rglob("_core*.so")) for a, w in WT.items()}
MD5 = {a: hashlib.md5(f.read_bytes()).hexdigest()[:10] for a, f in SO.items()}
SRC = {a: subprocess.run(["git", "-C", str(w), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip() for a, w in WT.items()}
# 測る台本を同じプロセスで動かし、終わりに実際に読み込まれた .so の場所を出す
WRAP = "import sys,runpy,atexit\natexit.register(lambda: print('SO', sorted({l.split()[-1] for l in open('/proc/self/maps') if 'enomoto_solver/_core' in l}), file=sys.stderr))\nsys.argv=sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')"
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
for i, (p, q, s) in enumerate(JOBS):
    if (p, q, s) in done: continue
    k = Q9.index(q) + ["10teams", "rout", "mas76", "roll3000"].index(p) + s; rows = []
    for a in ARMS if k % 2 else ARMS[::-1]:
        env = dict(env0, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS=T, PYTHONPATH=str(WT[a] / "python"))
        if q != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
        env.update(EX); f = p if q == "x1" else f"{p}__{q}"; t0 = time.time()
        try:
            r = subprocess.run([sys.executable, "-c", WRAP, str(WT["tip"] / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{f}.mps"), "--time-limit", str(TL), "--threads", T], env=env, cwd="/", capture_output=True, text=True, errors="replace", timeout=TL * 3)
            js = [l for l in r.stdout.splitlines() if l.startswith("{")]; err = r.stderr; res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
        except subprocess.TimeoutExpired as e: res = {"status": "hang"}; err = (e.stderr or b"").decode(errors="replace")
        if res["status"] == "crash": sys.exit("落ち: " + err[-1500:])
        so = [l for l in err.splitlines() if l.startswith("SO ")]
        with gzip.open(LOGS / f"{NAME}_{a}_{p}_{q}_s{s}.log.gz", "wt") as g: g.write(err)
        if res["status"] not in ("hang", "crash") and (not so or so[-1] != f"SO ['{SO[a]}']"): sys.exit(f"違う .so: {so} ({a})")
        rows.append({"problem": p, "order": q, "seed": s, "arm": a, "threads": int(T), "tl": TL, "src": SRC[a], "so": str(SO[a]), "md5": MD5[a], "extra": EX, "wall": round(time.time() - t0, 1), "result": res})
        print(time.strftime("%H:%M:%S"), NAME, a, p, q, s, res.get("status"), res.get("nodes"), res.get("time"), res.get("objective"), flush=True)
    with open(OUT, "a") as g: g.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
print("全部済み", flush=True)

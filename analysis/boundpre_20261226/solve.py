"""縮んだ問題を解く比べ (1T・300 秒・種 1、直列): python3 solve.py <作業木> <作業表.json> <結果.jsonl>。続きから回る。走る間は計測中の印を置く。
作業表 = [問題, …]。腕 a = 元のまま、b = 目的に上限 U (lu.json、60 秒までの解) を入れたもの。同じ問題の 2 腕を続けて走らせる。
b の時間に足す「U を得るまでの秒」は lu.json の Ut (sidebyside_20261224 などの記録の trace の時刻)。b で新しい解が出なければ解は U のまま。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(sys.argv[1]).resolve(); JOBS = json.load(open(sys.argv[2])); OUT = Path(sys.argv[3]); LU = json.load(open(D / "lu.json")); MAIN = D.parents[1]
done = {(r["p"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
_a = sys.argv; sys.argv = ["pre.py", str(WT), "/dev/null", "1", "-"]; __file__ = str(D / "pre.py")
exec((D / "pre.py").read_text().split("with ThreadPoolExecutor")[0]); D = Path(__file__).resolve().parent
OUT = Path(_a[3]); TL = float(os.environ.get("BP_TL", "300")); SEED = int(os.environ.get("BP_SEED", "1"))
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat boundpre {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
try:
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED))
    for p in JOBS:
        for arm in "ab":
            if (p, arm, SEED) in done: continue
            with tempfile.TemporaryDirectory() as T:
                f = Path(T) / "m.mps"; bound(rb.fetch(p, MAIN / ".miplib_cache"), f, None, LU[p]["U"] if arm == "b" else None); t0 = time.time()
                try: r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", str(TL), "--threads", "1"], env=e, cwd="/", capture_output=True, text=True, timeout=TL * 3 + 300)
                except subprocess.TimeoutExpired: res = {"status": "hang"}
                else: js = [l for l in r.stdout.splitlines() if l.startswith("{")]; res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode, "err": r.stderr[-300:]}
            with open(OUT, "a") as g: g.write(json.dumps(dict(p=p, arm=arm, seed=SEED, tl=TL, wall=round(time.time() - t0, 1), U=LU[p]["U"], Ut=LU[p].get("Ut"), result=res)) + "\n")
            print(time.strftime("%H:%M:%S"), p, arm, *(res.get(k) for k in ("status", "objective", "bound", "root_bound", "nodes", "time")), flush=True)
finally:
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()

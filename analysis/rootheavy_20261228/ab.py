"""BGHALT_CAP の比べ (同じ版・同じ台・直列、問題と種ごとに腕の順を入れ替える)。python3 ab.py <作業木> <出力.jsonl> <スレッド> <秒> <種,…> <腕,…> 問題…
腕: off・cap (BGHALT_CAP=1)・hf (HEURBAL=f)・h1 (HEURBAL=1)・xo/xt (XO_PUSH_TRIAL の切/入、押し出しの行つき)。ログは logs/ab_<腕>_<問題>_t<スレッド>_s<種>.log.gz (行頭はプロセスの始めからの秒)"""
import atexit, gzip, json, os, signal, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]).resolve(); OUT = D / sys.argv[2]; TH, TL = sys.argv[3], sys.argv[4]
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat rootheavy ab\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
ENV = {"off": {}, "cap": {"ENOMOTO_MIP_BGHALT_CAP": "1"}, "hf": {"ENOMOTO_MIP_HEURBAL": "f"}, "h1": {"ENOMOTO_MIP_HEURBAL": "1"}, "xo": {"ENOMOTO_DEBUG_CROSSOVER": "1"}, "xt": {"ENOMOTO_DEBUG_CROSSOVER": "1", "ENOMOTO_XO_PUSH_TRIAL": "1"}}
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base["OPENBLAS_NUM_THREADS"] = "1"
done = {(r["p"], r["arm"], r["s"], r["th"], r["tl"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
arms = sys.argv[6].split(","); i = 0
for s in sys.argv[5].split(","):
    for p in sys.argv[7:]:
        i += 1
        for a in (arms if i % 2 else arms[::-1]):
            if (p, a, s, TH, TL) in done: continue
            e = dict(base, PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS=TH, **ENV[a]); t0 = time.time()
            q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", TH], env=e, cwd="/", stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
            so = []; th = threading.Thread(target=lambda: so.extend(q.stdout)); th.start(); W = []
            with gzip.open(D / f"logs/ab_{a}_{p}_t{TH}_s{s}.log.gz", "wt") as f:
                for l in q.stderr:
                    f.write(f"{time.time() - t0:8.2f} {l}")
                    if any(k in l for k in ("BGHALT_CAP: halting", "after the wait cap", "determ: waited", "background cuts: ", "PRECHAIN L: 1-thread", "push trial", "CROSSOVER megiddo", "giving up the")): W.append(f"{time.time() - t0:.1f} {l.strip()[:200]}")
            q.wait(); th.join(); js = [l for l in so if l.startswith("{")]
            r = dict(p=p, arm=a, s=s, th=TH, tl=TL, wall=round(time.time() - t0, 1), rc=q.returncode, result=json.loads(js[-1]) if js else None, notes=W[-8:], src=SRC, at=time.strftime("%m-%d %H:%M"))
            open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, a, s, r["wall"], str(r["result"])[:260], flush=True)

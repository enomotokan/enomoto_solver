"""1 問を種ごとに 切・=2・=3 で回す: python3 seeds3.py 結果 作業木 MPS の置き場 上限秒 種,... 問題,... 同時の数。
同じ (問題, 種) の 3 腕は同じ作業者で続けて回し、腕の順は種ごとに回す。1T。続きから回る。計測中の印を置く"""
import atexit, json, os, re, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
OUT, WT, INST, TL, SEEDS, P, W = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5].split(","), sys.argv[6].split(","), int(sys.argv[7])
MARK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat pricedrop seeds3 {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1")
done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def run(j):
    k, p, s = j; A = ["0", "2", "3"]
    for arm in A[k % 3:] + A[:k % 3]:
        if (p, int(s), arm) in done: continue
        env = dict(env0, ENOMOTO_T_MIP_SEED=s, ENOMOTO_T_PRICE_DROP=arm)
        pr = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{INST}/{p}.mps.gz", "--time-limit", TL, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
        res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
        num = lambda pat: (lambda m: m and [int(x) for x in re.findall(r"\d+", m.group(0))])(re.search(pat, pr.stderr))
        r = {"problem": p, "seed": int(s), "arm": arm, "tl": int(TL), "at": time.strftime("%m-%d %H:%M"), "fired": num(r"PRICEDROP fired: .*"), "pd": num(r"PRICEDROP: .*"),
             "it": num(r"RANGECHK: dual simplex iterations \d+ \(polish calls \d+, polish iterations \d+"), **{x: res.get(x) for x in ("status", "objective", "bound", "nodes", "time")}}
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, s, arm, r["status"], round(r["time"] or 0, 1), r["fired"], flush=True)
with ThreadPoolExecutor(W) as ex: list(ex.map(run, [(k, p, s) for k, (p, s) in enumerate((p, s) for p in P for s in SEEDS)]))

"""(sweep_lp/run_ir.py の写し。版は WTREE の python/) 命令数 (valgrind --tool=cachegrind、キャッシュの模擬なし)。python3 run_ir.py jobs_ir13.json res_ir13.jsonl [並列 4]
valgrind の下は約 20 倍遅いので、時計を 1/60 にする slowclk.c を LD_PRELOAD して、時計を見る判断を普段の走りに近づける
(同じ腕の 2 本で dcmulti・rout とも命令数の差 0.005% 以下、道筋も普段の走りと同じ)。命令数は台の揺れ・並列に影響されないので 4 本並列。
計測中の印 <git dir>/measuring を置く。仕事の形は run_ceil.py と同じ。続きから回る。"""
import atexit, json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; VER = Path(os.environ.get("WTREE", "/home/user/es_dom"))
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); P = int(sys.argv[3]) if len(sys.argv) > 3 else 4
SO = Path("/tmp/slowclk_cutpred.so"); SRCC = D.parent / "dynparam_20261223" / "sweep_lp" / "slowclk.c"
subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(SO), str(SRCC)], check=True)
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
git = lambda *a: subprocess.run(["git", "-C", str(WT), *a], capture_output=True, text=True).stdout.strip()
SRC = subprocess.run(["git", "-C", str(VER), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip() + "+"; MARK = Path(git("rev-parse", "--absolute-git-dir")) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat ir {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True) if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") else None)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(VER / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DYNCOUNT="lp", LD_PRELOAD=str(SO), SLOWCLK="60", PYTHONHASHSEED="0")
lock = threading.Lock()
def run(j):
    p, seed, tl, tag, rep, extra = j
    if (tag, p, seed) in done: return
    mps = rb.fetch(p, WT / ".miplib_cache"); t0 = time.time()
    pr = subprocess.run(["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null", sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                        env={**env0, "ENOMOTO_T_MIP_SEED": str(seed), **extra}, capture_output=True, text=True, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    dc = next((json.loads(l[9:]) for l in pr.stderr.splitlines() if l.startswith("DYNCOUNT {")), None)
    m = re.search(r"I\s+refs:\s+([\d,]+)", pr.stderr)
    with lock:
        with open(OUT, "a") as f:
            f.write(json.dumps({"tag": tag, "problem": p, "seed": seed, "env": extra, "src": SRC, "result": res, "ir": int(m[1].replace(",", "")) if m else None, "dyncount": dc, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(tag, p, res.get("status"), res.get("nodes"), dc and dc["lp_iters"], m and m[1], round(time.time() - t0), flush=True)
with ThreadPoolExecutor(P) as ex: list(ex.map(run, JOBS))

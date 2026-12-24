"""PRICE_DROP の計測: python3 run.py 結果.jsonl 作業木 MPS の置き場 上限秒 スレッド数 種,... 問題,...|p58 [all]
1 問ずつ直列。入 (ENOMOTO_T_PRICE_DROP=1) を先に回し、「残した行」が 0 なら切と道筋が同じなので切を省く (skipped の行を書く)。all なら省かない。
続きから回る。計測中の印 <git dir>/measuring を置く。ログは logs/ (コミットしない)。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
OUT, WT, INST = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
TL, TH, SEEDS = int(sys.argv[4]), sys.argv[5], [int(s) for s in sys.argv[6].split(",")]
P = json.loads((MAIN / "analysis/lcggain_20261208/p58.json").read_text()) if sys.argv[7] == "p58" else sys.argv[7].split(",")
ALL = len(sys.argv) > 8 and sys.argv[8] == "all"
(D / "logs").mkdir(exist_ok=True)
done = {(r["problem"], r["seed"], r["arm"], r["threads"]): r for r in map(json.loads, open(OUT))} if OUT.exists() else {}
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat pricedrop {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=TH)


def put(r):
    done[r["problem"], r["seed"], r["arm"], r["threads"]] = r
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")


def run(p, seed, arm):
    if (p, seed, arm, int(TH)) in done: return done[p, seed, arm, int(TH)]
    env = dict(env0, ENOMOTO_T_MIP_SEED=str(seed), **({"ENOMOTO_T_PRICE_DROP": "1"} if arm == "on" else {}))
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(INST / f"{p}.mps.gz"), "--time-limit", str(TL), "--threads", TH],
                            env=env, capture_output=True, text=True, timeout=TL * 1.5 + 120, cwd="/")
        out, err, rc = pr.stdout, pr.stderr, pr.returncode
    except subprocess.TimeoutExpired as e:
        dec = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else (b or "")
        out, err, rc = dec(e.stdout), dec(e.stderr), "timeout"
    res = next((json.loads(l) for l in reversed(out.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc})
    m = re.search(r"PRICEDROP: pivot check failures (\d+) \(polish (\d+)\), dual solves with a failure (\d+), small rho rows kept (\d+)", err)
    k = re.search(r"RANGECHK: dual simplex iterations (\d+) \(polish calls (\d+), polish iterations (\d+)", err)
    with gzip.open(D / "logs" / f"{p}_s{seed}_t{TH}_{arm}.log.gz", "wt") as f: f.write(out + "\n" + err)
    r = {"problem": p, "seed": seed, "arm": arm, "threads": int(TH), "tl": TL, "src": SRC, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M"),
         "pd": m and [int(x) for x in m.groups()], "it": k and [int(x) for x in k.groups()],
         **{x: res.get(x) for x in ("status", "objective", "bound", "nodes", "time", "rc")}}
    put(r); print(p, seed, arm, r["status"], r["time"], r["pd"], flush=True)
    return r


for seed in SEEDS:
    for p in P:
        a = run(p, seed, "on")
        if not ALL and a["pd"] and a["pd"][3] == 0:
            if (p, seed, "off", int(TH)) not in done: put({**a, "arm": "off", "skipped": True})
        else:
            run(p, seed, "off")

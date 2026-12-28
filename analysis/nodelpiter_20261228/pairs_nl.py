"""根だけの形と既定の組を並列に回す: python3 pairs.py <作業表.json> <出力.jsonl> <作業木> <並列>
作業表の 1 行 = [問題, 種, 秒, スレッド, 札, {環境変数}] (同じ組の 2 腕は隣どうしに置く)。済んだ行は飛ばす。秒のほかに手間 (MIP: TICKS の total、1e-9 倍) を work に残す。計測中の印を置く。"""
import atexit, json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
MAIN = Path(__file__).resolve().parents[2]; J = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); WT = Path(sys.argv[3]).resolve(); N = int(sys.argv[4])
done = {(r["tag"], r["problem"], r["th"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); lk = threading.Lock()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
M = MAIN / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat {OUT.name}\n"); atexit.register(lambda: M.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
def one(x):
    n, seed, tl, th, tag, ex = x
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS=str(th)); env.update(ex); t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / f".miplib_cache/{n}.mps"), "--time-limit", str(tl), "--threads", str(th)], capture_output=True, env=env, timeout=tl * 1.5 + 200, cwd="/"); o, e, rc = p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired: o, e, rc = "", "", "killed"
    res = next((json.loads(l) for l in reversed(o.splitlines()) if l.startswith("{")), {"status": f"crash rc={rc}", "err": e[-300:]}); res.pop("trace", None)
    if rc == -15: return  # 台の再起動などで外から止められた求解は残さない (続きから回すときに測り直す)
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", e, re.M)
    with lk:
        with open(OUT, "a") as f: f.write(json.dumps(dict(problem=n, seed=seed, tl=tl, th=th, tag=tag, env=ex, src=SRC, work=max(map(int, m)) * 1e-9 if m else None, result=res, nl={a: [int(b), int(c), float(d)] for a, b, c, d in re.findall(r"^NLSUB (.+?) n (\d+) iters (\d+) secs (\S+)", e, re.M)}, wall=round(time.time() - t0, 1), at=time.strftime("%m-%d %H:%M:%S"))) + "\n")
        print(tag, n, f"t{th} s{seed}", res.get("status"), res.get("objective"), round(time.time() - t0, 1), flush=True)
with ThreadPoolExecutor(N) as ex: list(ex.map(one, [x for x in J if (x[4], x[0], x[3], x[1]) not in done]))

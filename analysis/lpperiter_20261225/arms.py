"""試作の腕を 1 問ずつ直列に回す: python arms.py <作業表.json> <出力.jsonl>
作業表の 1 行 = [問題, 種, 秒, スレッド, 札, {環境変数}]。済んだ行は飛ばす。ログは logs/<札>_<問題>_t<T>_s<種>.log.gz。計測中の印を置く。"""
import atexit, gzip, json, os, resource, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; sys.path.insert(0, str(WT / "scripts"))
from run_miplib_benchmark import fetch
J = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); LG = D / "logs"; LG.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["th"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
M = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat polishroot_20261224\n"); atexit.register(lambda: M.unlink(missing_ok=True))
T0 = time.time(); MAXS = float(os.environ.get("RUN_MAXS", "inf"))
for n, seed, tl, th, tag, ex in J:
    if (tag, n, th, seed) in done: continue
    if time.time() - T0 > MAXS: break
    mps = fetch(n, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed)); env.update(ex); t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=tl * 1.5 + 200); txt, rc = p.stdout.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired as e: txt, rc = (e.stdout or b"").decode(errors="replace"), "killed"
    with gzip.open(LG / f"{tag}_{n}_t{th}_s{seed}.log.gz", "wt") as f: f.write(txt)
    res = next((json.loads(l) for l in reversed(txt.splitlines()) if l.startswith('{"status"')), {"status": f"crash rc={rc}"})
    res.pop("trace", None)
    # 子の最大 RSS (この台本が始まってからの最大なので、1 本ずつ別の起動にしたときだけ、その本の値)
    res["rss_mb_max"] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
    with open(OUT, "a") as f: f.write(json.dumps(dict(problem=n, seed=seed, tl=tl, th=th, tag=tag, env=ex, result=res, wall=round(time.time() - t0, 1), at=time.strftime("%m-%d %H:%M:%S"))) + "\n")
    print(tag, n, f"t{th} s{seed}", *(res.get(k) for k in ("status", "objective", "bound", "nodes")), round(time.time() - t0, 1), flush=True)

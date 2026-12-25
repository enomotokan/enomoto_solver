"""当方と HiGHS 1.16.1 を同じ台で続けて直列に回す: python run.py <作業表.json> <出力.jsonl>
作業表の 1 行 = [札, 問題 (または MPS の道), "ours"|"highs", 種, 秒, {環境変数}]。済んだ行は飛ばす。ログは logs/<札>_<問題>_<ソルバー>.log.gz。
計測の間は計測中の印 <git dir>/measuring を置く (build_checked・push_checked が止まる)。"""
import atexit, gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
jobs = json.loads(Path(sys.argv[1]).read_text()); OUT = Path(sys.argv[2])
done = {(r["tag"], r["problem"], r["solver"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
gd = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
SW = os.environ.get("SOLVER_WT", str(WT))  # 当方を読む作業木 (版を固定するため。PYTHONPATH に足す)
src = subprocess.run(["git", "-C", SW, "log", "-1", "--format=%h", "--", "src", "Cargo.toml", "Cargo.lock", "python"], capture_output=True, text=True).stdout.strip()
cpu = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
M = gd / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat boundgap_20261224\n"); atexit.register(lambda: M.unlink(missing_ok=True))
LG = OUT.resolve().parent / "logs"; LG.mkdir(exist_ok=True)  # ログは出力の隣の logs/
T0 = time.time(); MAXS = float(os.environ.get("RUN_MAXS", "inf"))  # この秒を過ぎたら次の回を始めずに終わる (途中で push するため)
for tag, prob, sol, seed, tl, envx in jobs:
    if time.time() - T0 > MAXS and sol == "ours": break
    name = Path(prob).stem
    if (tag, name, sol, seed) in done: continue
    mps = Path(prob) if prob.endswith(".mps") else WT / ".miplib_cache" / f"{prob}.mps"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["PYTHONPATH"] = SW + "/python" + (":" + os.environ["PYTHONPATH"] if os.environ.get("PYTHONPATH") else "")
    if sol == "ours": env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed))
    else:
        env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        o = envx.pop("HIGHS_OPT", ""); env["ENOMOTO_BENCH_HIGHS_OPT"] = ",".join(filter(None, [f"random_seed={seed}", o]))
    env.update(envx)
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{sol}", str(mps), "--time-limit", str(tl), "--threads", os.environ.get("RUN_TH", "1")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=tl * 1.5 + 200)
        txt, rc = p.stdout.decode(errors="replace"), p.returncode
    except subprocess.TimeoutExpired as e:
        txt, rc = (e.stdout or b"").decode(errors="replace"), "killed"
    with gzip.open(LG / f"{tag}_{name}_{sol}{'' if seed == 1 else f'_s{seed}'}.log.gz", "wt") as f: f.write(txt)
    res = next((json.loads(l) for l in reversed(txt.splitlines()) if l.startswith('{"status"')), {"status": f"crash rc={rc}"})
    row = dict(tag=tag, problem=name, solver=sol, seed=seed, tl=tl, env=envx, result=res, wall=round(time.time() - t0, 1), src=src, cpu=cpu, at=time.strftime("%m-%d %H:%M:%S"))
    with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(tag, name, sol, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), row["wall"], flush=True)

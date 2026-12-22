"""案 5 (HEAD5 の 2026-12-22 の依頼): 片方の前処理の後の問題をもう片方に解かせて差を切り分ける。
python3 cross.py <問題> → res_cross.jsonl・logs_<問題>_<解き手>_<入力>.log.gz。1T・600 秒・種 1、打ち切り値・開始解なし。
入力: orig (元の問題)、ours_pre (当方の ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED、主の求解の最初の前処理の後)、highs_pre (highspy の presolve + writePresolvedModel)。
前処理の後の問題は目的の定数項が違いうるので、比べるのは秒とノード数 (目的値は定数項の分ずれる)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]
p = sys.argv[1]
inp = {"orig": WT / ".miplib_cache" / f"{p}.mps", "ours_pre": D / f"{p}_ours_pre.mps", "highs_pre": D / f"{p}_highs_pre.mps"}
OUT = D / "res_cross.jsonl"
done = {(r["problem"], r["solver"], r["input"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0["OPENBLAS_NUM_THREADS"] = "1"
for solver in ("ours", "highs"):
    for name, f in inp.items():
        if (p, solver, name) in done: continue
        env = dict(env0)
        if solver == "ours": env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
        else: env.update(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT="random_seed=1")
        t0 = time.time()
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(f), "--time-limit", "600", "--threads", "1"], env=env, capture_output=True, text=True, timeout=1000)
        res = None
        for l in reversed(pr.stdout.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass  # noqa: E701
        res = res or {"status": "crash", "rc": pr.returncode}
        res.pop("solution", None)
        with gzip.open(D / f"logs_{p}_{solver}_{name}.log.gz", "wt") as g: g.write(pr.stderr if solver == "ours" else pr.stdout + "\n" + pr.stderr)
        src = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
        with open(OUT, "a") as g: g.write(json.dumps({"problem": p, "solver": solver, "input": name, "src": src, "result": res, "wall": round(time.time() - t0, 1)}) + "\n")
        print(p, solver, name, res.get("status"), res.get("time"), res.get("nodes"), res.get("objective"), flush=True)

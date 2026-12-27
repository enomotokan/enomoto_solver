"""README 2 節の腕を直列で回す: python3 run.py。続きから回る。問題ごとに q3〜q6 を作り、腕の順は乱数、終わったら消す。S_LIM 秒を過ぎたら新しい問題を始めない"""
import gzip, json, os, random, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_b"); T = Path("/tmp/claude-0/s/787853446234/scratchpad/scan"); LOG = T.parent / "sblog"; LOG.mkdir(exist_ok=True); OUT = D / "res.jsonl"
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
ARMS = [("en", v) for v in ("x1", "q3", "q4", "q5", "q6")] + [("s", v) for v in ("x1", "q4", "q5")] + [("hg", v) for v in ("x1", "q4", "q5", "q6")]
done = {(r["p"], r["arm"], r["v"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); t0 = time.time(); lim = float(os.environ.get("S_LIM", 1e9))
for p in json.load(open(D / "problems.json")):
    todo = [a for a in ARMS if (p, *a) not in done]
    if not todo or time.time() - t0 > lim: continue
    random.Random("order:" + p).shuffle(todo); here = M / ".miplib_cache" / f"{p}.mps"; src = here if here.exists() else rb.fetch(p, T)
    t = T / "in" / p; t.mkdir(parents=True, exist_ok=True); ln = t / f"{p}.mps"; ln.unlink(missing_ok=True); ln.symlink_to(src); F = {"x1": src}
    for k in "3456":
        F["q" + k] = T / f"q{k}_{p}.mps"; subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(ln), str(F["q" + k]), k], check=True)
    for arm, v in todo:
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1")
        if arm == "hg": env.update(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT="random_seed=1")
        else: env.update(PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", **({"ENOMOTO_MIP_REORDER": "s"} if arm == "s" else {}))
        try:
            r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-highs" if arm == "hg" else "--worker-ours", str(F[v]), "--time-limit", "60", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=600)
            js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}; log = r.stderr + (r.stdout if arm == "hg" else "")
        except subprocess.TimeoutExpired: x = {"status": "hang"}; log = ""
        with gzip.open(LOG / f"{p}__{arm}_{v}.log.gz", "wt") as f: f.write(log)
        open(OUT, "a").write(json.dumps(dict(p=p, arm=arm, v=v, status={"Optimal": "optimal", "Time limit reached": "time_limit"}.get(x.get("status"), x.get("status")), time=x.get("time"), nodes=x.get("nodes"), obj=x.get("objective"), re=[l.strip() for l in log.splitlines() if "MIP: REORDER" in l][:1])) + "\n")
        print(time.strftime("%H:%M:%S"), p, arm, v, x.get("status"), x.get("nodes"), x.get("time"), flush=True)
    for k in "3456": F["q" + k].unlink(missing_ok=True)
    if src != here: src.unlink(missing_ok=True)
print("end", flush=True)

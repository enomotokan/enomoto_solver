"""根のサブ MIP の調べ (2026-12-01): python run.py RES.jsonl PROBS CFGS THREADS TL SEEDS
PROBS = "a,b"、名前が highs で始まれば HiGHS (--worker-highs、random_seed=種、ENOMOTO_BENCH_HIGHS_OPT は追加の分)、CFGS = "名前:ENV=値;ENV=値|名前2:..." (名前だけなら既定)、SEEDS = "1,2"。
ログは logs/{問題}_{名前}_t{T}_s{種}.log.gz。途中から再開できる。ほかの ENOMOTO_ は外す。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
out = D / sys.argv[1]; probs = sys.argv[2].split(","); T = sys.argv[4]; tl = sys.argv[5]; seeds = [int(s) for s in sys.argv[6].split(",")]
cfgs = []
for c in sys.argv[3].split("|"):
    name, _, envs = c.partition(":")
    cfgs.append((name, dict(e.split("=", 1) for e in envs.split(";") if e)))
L = D / "logs"; L.mkdir(exist_ok=True)
done = set()
if out.exists():
    for l in out.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
for p in probs:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for s in seeds:
        for name, ev in cfgs:
            if (p, name, int(T), s) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS=T, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s)); env.update(ev)
            kind = "highs" if name.startswith("highs") else "ours"
            if kind == "highs":
                env.update(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=",".join(filter(None, [f"random_seed={s}", ev.get("ENOMOTO_BENCH_HIGHS_OPT", "")])))
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{kind}", str(mps), "--time-limit", tl, "--threads", T],
                                cwd=WT, env=env, capture_output=True, text=True)
            (L / f"{p}_{name}_t{T}_s{s}.log.gz").write_bytes(gzip.compress((pr.stderr + pr.stdout).encode()))
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
            with open(out, "a") as f:
                f.write(json.dumps({"problem": p, "cfg": name, "env": ev, "threads": int(T), "seed": s, "tl": float(tl), "result": res, "wall": round(time.time() - t0, 1)}) + "\n")
            print(p, name, T, s, res.get("status"), res.get("objective"), res.get("nodes"), res.get("time"), flush=True)

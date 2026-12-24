"""1T の計測 (直列)。python3 run_pred.py jobs.json res.jsonl
jobs.json は [[問題, 種, 時間の上限, 札, {環境変数}], ...]。書いた順に回し、続きから回る (札・問題・種)。版は環境変数 WTREE (既定 /home/user/es_dom) の python/。
ノード数・目的値と DYNCOUNT の行、子のプロセスの CPU 秒を残す。"""
import json, os, resource, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; REPO = D.parents[1]; WT = Path(os.environ.get("WTREE", "/home/user/es_dom"))
sys.path.insert(0, str(REPO / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
key = lambda r: (r["tag"], r["problem"], r["seed"])
done = {key(r) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
cpu = lambda: (lambda u: u.ru_utime + u.ru_stime)(resource.getrusage(resource.RUSAGE_CHILDREN))
for p, seed, tl, tag, extra in JOBS:
    if (tag, p, seed) in done: continue
    mps = rb.fetch(p, REPO / ".miplib_cache"); c0 = cpu()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                        env={**env0, "ENOMOTO_T_MIP_SEED": str(seed), **extra}, capture_output=True, text=True, timeout=tl * 1.5 + 200, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    dc = next((json.loads(l[9:]) for l in pr.stderr.splitlines() if l.startswith("DYNCOUNT {")), None)
    if dc: dc = {k: v for k, v in dc.items() if v and k.startswith(("p8", "pr_", "ps_", "pe_", "lp_", "cut_", "sk_"))}
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "seed": seed, "tl": tl, "env": extra, "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "rc") if res.get(k) is not None}, "dyncount": dc, "cpu": round(cpu() - c0, 3)}) + "\n")
    print(tag, p, seed, res.get("status"), res.get("nodes"), round(res.get("time") or 0, 2), flush=True)

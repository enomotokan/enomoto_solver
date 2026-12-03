"""neos-3216931-puriri・neos-2746589-doon の深掘り (analysis/deep_puriri_20261203): 設定ごとに 1T/4T × 種を 600 秒で回し、
`ENOMOTO_MIP_LOG=1` のログを logs/<名前>_<問題>_<T>t_s<種>.log.gz に、結果を <名前>.jsonl に書く。既にある回は飛ばす。
使い方 (リポジトリの根から): python analysis/deep_puriri_20261203/run.py <名前> [環境変数=値 ...]
  名前の後の引数は求解に足す環境変数。問題・スレッド・種は PROBS・THREADS・SEEDS (環境変数 DP_PROBS・DP_THREADS・DP_SEEDS で上書き)。
  DP_PY を与えると、その python で回す (0.2.1 の venv など)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
NAME = sys.argv[1]
EXTRA = dict(a.split("=", 1) for a in sys.argv[2:])
PROBS = os.environ.get("DP_PROBS", "neos-3216931-puriri,neos-2746589-doon").split(",")
THREADS = [int(t) for t in os.environ.get("DP_THREADS", "4,1").split(",")]
SEEDS = [int(s) for s in os.environ.get("DP_SEEDS", "1,2,3").split(",")]
PY = os.environ.get("DP_PY", sys.executable)
TL = 600
OUT = D / f"{NAME}.jsonl"
(D / "logs").mkdir(exist_ok=True)
done = {(r["problem"], r["threads"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for p in PROBS:
    for th in THREADS:
        for sd in SEEDS:
            if (p, th, sd) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(sd), "ENOMOTO_MIP_LOG": "1"}, **EXTRA)
            t0 = time.time()
            pr = subprocess.run([PY, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(TL), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3)
            last = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            final = json.loads(last[-1]) if last else None
            with gzip.open(D / "logs" / f"{NAME}_{p}_{th}t_s{sd}.log.gz", "wt") as f:
                f.write(pr.stderr)
            row = {"problem": p, "cfg": NAME, "extra": EXTRA, "threads": th, "seed": sd, "tl": TL, "final": final, "wall": round(time.time() - t0, 1)}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            fz = final or {}
            print(p, th, sd, fz.get("status"), fz.get("objective"), fz.get("first_solution_time"), fz.get("first_solution_objective"), row["wall"], flush=True)

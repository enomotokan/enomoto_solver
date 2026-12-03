"""深掘り用 (親の依頼、gap_others_20261203 の候補 6・10): python run.py 問題 設定 スレッド 種 [秒] → deep/問題_設定_T{t}_s{種}.log と res.jsonl。
設定: def (既定)、tgs (`HYBRID=tg LCGGAP=s`)、etgs (`HYBRID=etg LCGGAP=s`、副の流れも)、lcg2 (`LCG2=1`、根で半分)、ほかは `名=値,名=値` の形。
`ENOMOTO_MIP_LOG` つきで解き、最後の結果の行を res.jsonl に足す。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
prob, conf, th, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
tl = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0
CONFS = {"def": {}, "tgs": {"ENOMOTO_MIP_HYBRID": "tg", "ENOMOTO_MIP_LCGGAP": "s"}, "etgs": {"ENOMOTO_MIP_HYBRID": "etg", "ENOMOTO_MIP_LCGGAP": "s"},
         "lcg2": {"ENOMOTO_MIP_LCG2": "1"}}
extra = CONFS[conf] if conf in CONFS else dict(kv.split("=", 1) for kv in conf.split(","))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", **extra)
log = D / f"{prob}_{conf.replace('=', '-').replace(',', '_')}_T{th}_s{seed}.log"
t0 = time.time()
with open(log, "w") as f:
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{prob}.mps"), "--time-limit", str(tl), "--threads", str(th)],
                       cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True)
res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
row = {"problem": prob, "conf": conf, "env": extra, "threads": th, "seed": seed, "tl": tl, "status": res.get("status"), "objective": res.get("objective"),
       "bound": res.get("bound"), "nodes": res.get("nodes"), "time": res.get("time"), "first_solution_time": res.get("first_solution_time"), "wall": round(time.time() - t0, 1)}
with open(D / "res.jsonl", "a") as f:
    f.write(json.dumps(row) + "\n")
print(json.dumps(row), flush=True)

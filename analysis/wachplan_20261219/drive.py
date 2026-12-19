"""wachplan の再現ドライバ。引数: 出力jsonl ラベル=作業木:スレッド:種[:K=V,...] ..."""
import json, os, subprocess, sys, time
from pathlib import Path
OUT = Path(sys.argv[1]); LOG = OUT.parent / "logs"
MPS = "/home/user/es_rel240e/.miplib_cache/wachplan.mps"
TL = float(os.environ.get("WACH_TL", "600"))
done = set()
if OUT.exists():
    done = {json.loads(l)["label"] for l in OUT.read_text().splitlines() if l.strip()}
for spec in sys.argv[2:]:
    label, rest = spec.split("=", 1)
    if label in done: continue
    parts = rest.split(":"); wt, th, seed = parts[0], parts[1], parts[2]
    extra = dict(kv.split("=", 1) for kv in parts[3].split(",")) if len(parts) > 3 and parts[3] else {}
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "WACH_TL"}
    env.update({"PYTHONPATH": f"{wt}/python", "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": th,
                "ENOMOTO_T_MIP_SEED": seed, "ENOMOTO_MIP_TRACE_INC": "1"})
    env.update(extra)
    t0 = time.time()
    lf = LOG / f"{label}.err"
    with open(lf, "w") as ef:
        p = subprocess.run([sys.executable, f"{wt}/scripts/run_miplib_benchmark.py", "--worker-ours", MPS,
                            "--time-limit", str(TL), "--threads", th], env=env, stdout=subprocess.PIPE, stderr=ef, text=True, cwd="/")
    try: res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "rc": p.returncode}
    rec = {"label": label, "wt": wt, "threads": th, "seed": seed, "extra": extra, "res": res, "wall": round(time.time() - t0, 1)}
    with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
    print(label, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), round(res.get("time") or 0, 1), flush=True)

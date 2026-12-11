"""HYBRID の組み合わせ (e と t、HJZ2 の NODEROLE=rtc、Gm3w の LCG の g) の前後比べ (README 22 節) の、悪くなった所の切り分け。
組み合わせから 1 つずつ抜いた形で、4T の supportcase6 と 1T の mzzv11 を種 1 で解く。
結果は res_combo_iso.jsonl (同じ行があれば飛ばす)。当方の呼び方は run.py と同じ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
JOBS = [("supportcase6", 4), ("mzzv11", 1)]
CFG = {"no_e": {"ENOMOTO_MIP_HYBRID": "lrapgt", "ENOMOTO_MIP_NODEROLE": "rtc"},
       "no_t": {"ENOMOTO_MIP_HYBRID": "elrapg", "ENOMOTO_MIP_NODEROLE": "rtc"},
       "no_g": {"ENOMOTO_MIP_HYBRID": "elrapt", "ENOMOTO_MIP_NODEROLE": "rtc"},
       "no_rtc": {"ENOMOTO_MIP_HYBRID": "elrapgt"},
       "e_only": {"ENOMOTO_MIP_HYBRID": "e"}}
TL = 60
OUT = D / "res_combo_iso.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
SEED = 1
for p, th in JOBS:
    if True:
        for c in CFG:
            if (p, c, th, SEED) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(SEED))
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                 "--time-limit", str(TL), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "err": pr.stderr[-500:]}
            res.pop("x", None)
            row = {"problem": p, "cfg": c, "threads": th, "seed": SEED, "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, th, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), flush=True)

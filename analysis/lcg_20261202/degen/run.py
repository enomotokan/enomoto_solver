"""親の依頼 (利用者の発案): 根の LP の双対退化の度合い d で LCG の腕を偏らせる (LCGGAP の d・m、analysis/lcg_20261202 21 節) の比べ。
設定: c7 (combo7 = HYBRID=elrapgtufn + NODEROLE=rtc + LCGGAP=su)、c7d (LCGGAP=sud、q = d)、c7m (LCGGAP=sum、q = 1 − (1 − g)(1 − d))。
問題: chromaticindex512 (1T・4T、600 秒)、bnatt500 (1T、600 秒)、mzzv42z (1T、60 秒)、neos-662469 (1T・4T、60 秒)。種 1〜3。
ENOMOTO_MIP_LOG つきで解き、ログ (d の値の行を含む) を logs/ に、結果を res.jsonl に (同じ行があれば飛ばす)。
python run.py [問題の絞り込み (カンマ区切り)]"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
JOBS = [("neos-662469", 1, 60), ("neos-662469", 4, 60), ("mzzv42z", 1, 60), ("bnatt500", 1, 600), ("chromaticindex512", 1, 600), ("chromaticindex512", 4, 600)]
BASE = {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc"}
CFG = {"c7": dict(BASE, ENOMOTO_MIP_LCGGAP="su"), "c7d": dict(BASE, ENOMOTO_MIP_LCGGAP="sud"), "c7m": dict(BASE, ENOMOTO_MIP_LCGGAP="sum")}
only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for p, th, tl in JOBS:
    if only and p not in only:
        continue
    for seed in (1, 2, 3):
        for c in CFG:
            if (p, c, th, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_T{th}_s{seed}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(tl), "--threads", str(th)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            deg = [l for l in log.read_text(errors="replace").splitlines() if "root LP dual degeneracy" in l]
            row = {"problem": p, "cfg": c, "threads": th, "seed": seed, "tl": tl, "result": res, "degen": deg, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, th, seed, res.get("status"), res.get("objective"), res.get("time"), deg[:1], flush=True)
print("ALLDONE", flush=True)

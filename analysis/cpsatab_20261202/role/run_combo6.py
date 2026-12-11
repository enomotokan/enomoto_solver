"""HJZ2 が GU3W の run_combo5.py を写したもの (NODEROLE c の直し 6af21e8cf2 の後で測る)。元の説明: HYBRID の組み合わせ (e と t、HJZ2 の NODEROLE=rtc、Gm3w の LCG の g) に Gm3w の LCGGAP の s と、役の 1 回を自然な単位にする u を足した形の比べの測り直し (README 29 節)。目的のプロービングの含意の直し (28 節) の後で、ほかのビルド・fuzz と重ねずに測る。
10 問 (run.py と同じ) を、1T・4T、種 1〜3、60 秒で、既定と HYBRID=elrapgtu + NODEROLE=rtc + LCGGAP=s で解く。
結果は res_combo6.jsonl (同じ行があれば飛ばす)。当方の呼び方は run.py と同じ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent  # analysis/cpsatab_20261202/role
WT = D.parents[2]
PROBS = "comp07-2idx splice1k1 supportcase6 neos-662469 nursesched-medium-hint03 square47 30n20b8 mzzv11 wachplan cryptanalysiskb128n5obj16".split()
CFG = {"def6": {}, "combo6": {"ENOMOTO_MIP_HYBRID": "elrapgtu", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "s"}}
TL = 60
OUT = D / "res_combo6.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for th, SEED in [(t, s) for s in (1, 2, 3) for t in (1, 4)]:
    for p in PROBS:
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

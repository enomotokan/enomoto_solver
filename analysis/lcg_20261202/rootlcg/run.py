"""親の依頼 (A)・(B) の比べ (analysis/lcg_20261202 20 節): GU3W の 10 問 (hybrid_20261202 の run_combo5.py と同じ) を
1T・4T、種 1〜3、60 秒で、組み合わせ + f (cf)、+ (A) HYBRID の n (cfA)、+ (B) LCGGAP の u (cfB) で解く。
DEPDROP=0 (今の既定の DEPDROP=s は square47 で 300 秒越える。FinV が直し中) をどれにも付ける。
結果は res.jsonl (同じ行があれば飛ばすので、途中で止めても続きから回せる)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
PROBS = "comp07-2idx splice1k1 supportcase6 neos-662469 nursesched-medium-hint03 square47 30n20b8 mzzv11 wachplan cryptanalysiskb128n5obj16".split()
BASE = {"ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_DEPDROP": "0"}
CFG = {"cf": dict(BASE, ENOMOTO_MIP_HYBRID="elrapgtuf", ENOMOTO_MIP_LCGGAP="s"),
       "cfA": dict(BASE, ENOMOTO_MIP_HYBRID="elrapgtufn", ENOMOTO_MIP_LCGGAP="s"),
       "cfB": dict(BASE, ENOMOTO_MIP_HYBRID="elrapgtuf", ENOMOTO_MIP_LCGGAP="su")}
TL = 60
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for SEED in (1, 2, 3):
    for th in (1, 4):
        for p in PROBS:
            for c in CFG:
                if (p, c, th, SEED) in done:
                    continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(CFG[c], ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(SEED))
                t0 = time.time()
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(TL), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 900)
                js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
                res = json.loads(js[-1]) if js else {"status": "crash", "err": pr.stderr[-500:]}
                res.pop("x", None)
                row = {"problem": p, "cfg": c, "threads": th, "seed": SEED, "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "commit": commit}
                with open(OUT, "a") as f:
                    f.write(json.dumps(row) + "\n")
                print(p, c, th, SEED, res.get("status"), res.get("objective"), res.get("time"), flush=True)
print("ALLDONE", flush=True)

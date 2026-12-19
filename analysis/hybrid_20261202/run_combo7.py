"""組み合わせ (e・t・g・u・f と Gm3w の n、HJZ2 の NODEROLE=rtc の c の直しの後、LCGGAP=su) と既定の比べ (README 39 節、親の依頼)。
10 問を、1T・4T、種 1〜3、60 秒で、既定と HYBRID=elrapgtufn + NODEROLE=rtc + LCGGAP=su、n を抜いた elrapgtuf + rtc + LCGGAP=su で解く。
DEPDROP は既定のまま (94fb546d5 で期限の越えを直した)。
結果は res_combo7.jsonl (同じ行があれば飛ばす)。当方の呼び方は run.py と同じ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = "comp07-2idx splice1k1 supportcase6 neos-662469 nursesched-medium-hint03 square47 30n20b8 mzzv11 wachplan cryptanalysiskb128n5obj16".split()
CFG = {"def7": {}, "combo7": {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "su"},
       "combo7x": {"ENOMOTO_MIP_HYBRID": "elrapgtuf", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "su"}}
TL = 60
OUT = D / "res_combo7.jsonl"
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

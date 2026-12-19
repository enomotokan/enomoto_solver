"""試作 ENOMOTO_MIP_HYBRID の e (副の流れ) の 1T・種 1〜3 の前後比べ (README 20 節、前処理の腕の当たりに前処理の中の解も入れ、サブ MIP の中では呼び口を止めた形)。
nursesched-medium-hint03・mzzv11・splice1k1 を、1T、種 1〜3、60 秒で、既定と HYBRID=e で解く。
結果は res_first4.jsonl (同じ行があれば飛ばす)。当方の呼び方は run.py と同じ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = "nursesched-medium-hint03 mzzv11 splice1k1".split()
CFG = {"def": {}, "e": {"ENOMOTO_MIP_HYBRID": "e"}}
TL = 60
OUT = D / "res_first4.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for th, SEED in [(1, s) for s in (1, 2, 3)]:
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

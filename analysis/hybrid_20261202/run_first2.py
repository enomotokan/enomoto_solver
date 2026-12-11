"""試作 ENOMOTO_MIP_HYBRID の e (副の流れ、Fnaw の案 a) の最初の解の時刻の前後比べ (README 17 節)。
mzzv11・supportcase6・nursesched-medium-hint03・splice1k1 (前処理の後なら解ける問題) と highschool1-aigio・rail01 (根の LP が長い、参考) を、1T・4T、種 1、60 秒で、既定・HYBRID=e・HYBRID=elpt で解く。
結果は res_first2.jsonl (同じ行があれば飛ばす)。当方の呼び方は run.py と同じ。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
PROBS = "mzzv11 supportcase6 nursesched-medium-hint03 splice1k1 highschool1-aigio rail01".split()
CFG = {"def": {}, "e": {"ENOMOTO_MIP_HYBRID": "e"}, "elpt": {"ENOMOTO_MIP_HYBRID": "elpt"}}
TL, SEED = 60, 1
OUT = D / "res_first2.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for th in (1, 4):
    for p in PROBS:
        for c in CFG:
            if (p, c, th) in done:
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

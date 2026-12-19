"""DLSTRICT と成分分解の直しの確かめ: 成分分解を通る問題を 1T/4T・種 1・60 秒で解き、解の有無・目的値・時間を res.jsonl に書く。
python run.py [設定名 環境変数...] (既定は設定名 fix・環境変数なし)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
name = sys.argv[1] if len(sys.argv) > 1 else "fix"
extra = dict(a.split("=", 1) for a in sys.argv[2:])
PROBS = ["lectsched-5-obj", "academictimetablesmall", "neos-5052403-cygnet", "fiber", "icir97_tension", "seymour", "decomp2", "n5-3",
         "physiciansched6-2", "sing326", "neos-3004026-krka", "fhnw-binpack4-48"]
for p in PROBS:
    for th in (1, 4):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1", **extra)
        t0 = time.time()
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", str(th)],
                           cwd=WT, env=env, capture_output=True, text=True)
        res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
        row = {"conf": name, "env": extra, "problem": p, "threads": th, "status": res.get("status"), "objective": res.get("objective"), "time": res.get("time"),
               "first_solution_time": res.get("first_solution_time"), "wall": round(time.time() - t0, 1)}
        with open(D / "res.jsonl", "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, th, row["status"], row["objective"], round(row["time"] or 0, 2), flush=True)

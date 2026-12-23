"""ceil_cuts.md の計測: python3 run_arm.py 作業木 分
jobs_arm_s<種>.json を (問題, 種) の組ごとに ../run_dc.py へ渡し、res_arm.jsonl に足す。続きから回る。
決めた分を過ぎたら、組の切れ目で止まる (計測の間に push しないため、区切って走らせる)。"""
import itertools, json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2])
OUT = D / "res_arm.jsonl"
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
left = 0
for s in (1, 2):  # 種 3 は GGo5 が別の台で走らせる (ceil_cuts.md)
    for p, g in itertools.groupby(json.load(open(D / f"jobs_arm_s{s}.json")), key=lambda j: j[0]):
        g = [j for j in g if (j[4], j[0], j[2]) not in done]
        if not g: continue
        if time.time() > T1: left += len(g); continue
        J = D / "jobs_arm_now.json"; J.write_text(json.dumps(g))
        subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(J), str(OUT), WT], check=True)
        J.unlink()
print("残り", left, flush=True)

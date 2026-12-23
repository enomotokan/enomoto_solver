"""ceil_cuts.md の種 3 を GGo5 が引き取る分: python3 run_arm_s3r.py 作業木 分 [除く問題,...]
jobs_arm_s3.json を問題の後ろから (問題, 種) の組ごとに ../run_dc.py へ渡し、res_arm_s3_GGo5.jsonl に足す。続きから回る。
SWEEP-CUTS の res_arm.jsonl に種 3 の済んだ組があれば飛ばす。stop_s3r があれば組の切れ目で止まる。"""
import itertools, json, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = sys.argv[1]; T1 = time.time() + 60 * float(sys.argv[2])
skip = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else set()
OUT = D / "res_arm_s3_GGo5.jsonl"
def done():
    s = set()
    for f in (OUT, D / "res_arm.jsonl"):
        if f.exists(): s |= {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(f))}
    return s
groups = [(p, list(g)) for p, g in itertools.groupby(json.load(open(D / "jobs_arm_s3.json")), key=lambda j: j[0])]
left = 0
for p, g in reversed(groups):
    g = [j for j in g if (j[4], j[0], j[2]) not in done() and p not in skip]
    if not g: continue
    if time.time() > T1 or (D / "stop_s3r").exists(): left += len(g); continue
    J = D / "jobs_arm_s3r_now.json"; J.write_text(json.dumps(g))
    subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(J), str(OUT), WT], check=True)
    J.unlink()
print("残り", left, flush=True)

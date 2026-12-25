"""PROBE_SEPWORK で変わりうる問題のふるい: python3 sepscreen.py <作業木> <出力.jsonl> [--tl 60] [--threads 1] [--jobs 4]
P58 を既定 + 診断 (`ENOMOTO_MIP_PATHSTART_LOG=1`) で解き、試しの各ラウンドの分離の手間の割合 (PROBESEP の share) を集める。
割合が 0.05 を超えるラウンドが 1 つもなければ、札を入れても試しの手間は変わらない (sw.max(0.05))。"""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
a = argparse.ArgumentParser(); a.add_argument("wt"); a.add_argument("out"); a.add_argument("--tl", type=int, default=60); a.add_argument("--threads", type=int, default=1); a.add_argument("--jobs", type=int, default=4); A = a.parse_args()
WT = Path(A.wt).resolve(); sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb, probs  # noqa: E402,E401
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_PATHSTART_LOG="1")
    if A.threads > 1: env["ENOMOTO_MIP_THREADS"] = str(A.threads)
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", str(A.tl), "--threads", str(A.threads)], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    sh = [float(m) for m in re.findall(r"^PROBESEP .* share (\S+)", r.stderr, re.M)]
    return dict(p=p, rounds=len(sh), over=sum(s > 0.05 for s in sh), max=max(sh, default=0.0), rc=r.returncode)
for p in probs.PROBS: rb.fetch(p, MAIN / ".miplib_cache")
with ThreadPoolExecutor(A.jobs) as ex, open(A.out, "w") as f:
    R = list(ex.map(one, probs.PROBS))
    for r in R: f.write(json.dumps(r) + "\n")
H = sorted((r for r in R if r["over"]), key=lambda r: -r["max"])
print(f"{len(R)} 問、試しのある問題 {sum(r['rounds'] > 0 for r in R)}、割合が 0.05 を超えた問題 {len(H)}、落ち {sum(r['rc'] != 0 for r in R)}")
for r in H: print(f"{r['p']:24s} ラウンド {r['rounds']:3d} うち超えた {r['over']:3d} 最大 {r['max']:.3f}")
print(",".join(r["p"] for r in H))

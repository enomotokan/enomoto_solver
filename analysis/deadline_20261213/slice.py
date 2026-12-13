"""腕の切れの秒と手間を見る: python analysis/deadline_20261213/slice.py <問題> <秒> <出力> [環境変数=値 ...]
ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_GAPALLOC_DIAG=1 で 1T・種 1 で解き、標準エラーの `GAPALLOC b diag` の行から、腕ごとの切れ (手間) と
始めから終わりまでの秒を対にして出す (手間 1e9 ≒ 1 秒なら比は 1)。最後に戻った秒と状態も出す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
p, tl, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
env = dict(os.environ, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_GAPALLOC_DIAG="1", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
env.update(dict(a.split("=", 1) for a in sys.argv[4:]))
mps = rb.fetch(p, WT / ".miplib_cache")
t0 = time.time()
pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", "1"],
                    env=env, capture_output=True, text=True)
wall = time.time() - t0
lines = [l for l in pr.stderr.splitlines() if "GAPALLOC b diag" in l]
pairs, cur = [], None
for l in lines:
    m = re.search(r"arm (\d+) slice ([0-9.e+]+) \(([0-9.]+)s", l)
    if m: cur = (int(m[1]), float(m[2]), float(m[3])); continue
    m = re.search(r"arm (\d+) done \(([0-9.]+)s", l)
    if m and cur and cur[0] == int(m[1]):
        pairs.append({"arm": cur[0], "slice": cur[1], "t0": cur[2], "secs": float(m[2]) - cur[2]}); cur = None
res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash", "rc": pr.returncode}
rec = {"problem": p, "tl": float(tl), "env": sys.argv[4:], "wall": wall, "result": res, "pairs": pairs, "open": cur}
with open(out, "a") as f: f.write(json.dumps(rec) + "\n")
print(p, sys.argv[4:], "wall", round(wall, 2), res.get("status"), res.get("time"))
for a in sorted({x["arm"] for x in pairs}):
    xs = [x for x in pairs if x["arm"] == a]
    r = [x["secs"] / (x["slice"] * 1e-9) for x in xs if x["slice"] > 1e8]
    print(f"  腕 {a}: {len(xs)} 切れ、秒 / (手間 1e-9) 中央 {sorted(r)[len(r)//2] if r else float('nan'):.2f} 最大 {max(r) if r else float('nan'):.2f}、最長 {max(x['secs'] for x in xs):.1f} 秒")
if cur: print("  終わらなかった切れ", cur)

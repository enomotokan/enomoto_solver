# bis.py を回して first-parent の並び fp.txt を二分探索する。良し = 根のカットの輪の終わりの上界 > 850 (v031 は 870、先端は 818)。
# 使い方: python3 analysis/eilbis_20261224/drive.py [種]  (既に res.jsonl にある版は測り直さない)
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]
seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
fp = [l.strip() for l in open(D / os.environ.get("BIS_FP", "fp.txt")) if l.strip()]
XENV = json.loads(os.environ.get("BIS_ENV", "{}")); LO = os.environ.get("BIS_LO", "81a4496e24")
def get(c):
    for l in (D / "res.jsonl").read_text().splitlines() if (D / "res.jsonl").exists() else []:
        r = json.loads(l)
        if c.startswith(r["commit"]) and r["seed"] == seed and r.get("env", {}) == XENV: return r
    subprocess.check_call([sys.executable, str(D / "bis.py"), c, str(seed)], cwd=ROOT)
    return get(c)
good = lambda r: (r["cutloop"] or 0) > 850
lo, hi = -1, len(fp) - 1   # fp[lo] 良し (-1 は 0.3.0 81a4496e24)、fp[hi] 悪し
assert not good(get(fp[hi]))
while hi - lo > 1:
    m = (lo + hi) // 2; r = get(fp[m])
    print(f"[{m}] {fp[m][:10]} cutloop {r['cutloop']} probe {r['probe']} -> {'良' if good(r) else '悪'}", flush=True)
    if good(r): lo = m
    else: hi = m
print("境目:", fp[lo][:10] if lo >= 0 else LO, "(良) ->", fp[hi][:10], "(悪)")
subprocess.run(["git", "log", "-1", "--format=%h %ci %s", fp[hi]], cwd=ROOT)

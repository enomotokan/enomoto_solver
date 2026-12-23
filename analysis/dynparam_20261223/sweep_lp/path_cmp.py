"""DYNCOUNT なし・1・lag で道筋が同じかを、P58 の早く解ける問題 (lpc2 で 30 秒以内に最適) で比べる。python3 path_cmp.py > path_cmp.txt"""
import json, glob, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]; sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ps = sorted({r["problem"] for f in glob.glob(str(D / "res_lpc2_*")) for r in map(json.loads, open(f)) if r["result"]["status"] == "optimal" and r["result"]["time"] < 30})
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
def run(a):
    p, v = a; e = {**env0, **({"ENOMOTO_MIP_DYNCOUNT": v} if v else {})}
    o = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, WT / ".miplib_cache")), "--time-limit", "600", "--threads", "1"], env=e, capture_output=True, text=True, cwd="/").stdout
    r = next((json.loads(l) for l in reversed(o.strip().splitlines()) if l.startswith("{")), {}); return r.get("status"), r.get("nodes"), r.get("objective"), r.get("bound")
js = [(p, v) for p in ps for v in ("", "1", "lag")]
with ThreadPoolExecutor(4) as ex: R = dict(zip(js, ex.map(run, js)))
bad = 0
for p in ps:
    a = [R[p, v] for v in ("", "1", "lag")]; same = a[0] == a[1] == a[2]; bad += not same
    print(p, a[0] if same else a, "一致" if same else "違う")
print(f"{len(ps)} 問、違い {bad}")

"""P58 1T の道筋の比べ: 0.3.7 + lpguard (r037g) と、それに反転の線の直し (rangenoise_0.3.7.patch) を足した版 (r037h)。
python3 path58.py <上限秒> <出力.jsonl> <版の置き場.json> <並走>。解けた問題は状態・ノード数・目的値・下界、時間切れは最後のノード数を並べる (秒は目安)"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
W = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(W / "scripts"))
import run_miplib_benchmark as rb
V = json.load(open(sys.argv[3])); A = ("r037g", "r037h")
ps = [p for p in dict.fromkeys(x[0] for x in json.load(open(W / "analysis/infeas_20261224/jobs_p58_t1_s1.json"))) if (W / ".miplib_cache" / (p + ".mps")).exists()]
def f(a):
    p, v = a; m = rb.fetch(p, W / ".miplib_cache")
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=V[v], ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1")
    r = subprocess.run([sys.executable, V[v] + "/../scripts/run_miplib_benchmark.py", "--worker-ours", str(m), "--time-limit", sys.argv[1], "--threads", "1"], env=e, cwd="/", capture_output=True, text=True, errors="replace")
    o = [l for l in r.stdout.splitlines() if l.startswith("{")]; return p, v, json.loads(o[-1]) if o else {"status": "crash", "rc": r.returncode, "err": r.stderr[-300:]}
R = {}
with open(sys.argv[2], "w") as out, ThreadPoolExecutor(int(sys.argv[4])) as ex:
    for p, v, d in ex.map(f, [(p, v) for p in ps for v in A]): out.write(json.dumps({"p": p, "v": v, "r": d}) + "\n"); out.flush(); R[p, v] = d
k = lambda d: (d.get("status"), d.get("nodes"), d.get("objective"), d.get("bound")); same = tl = diff = 0
for p in ps:
    a, b = R[p, A[0]], R[p, A[1]]
    if a.get("status") == b.get("status") == "time_limit": tl += 1
    elif k(a) == k(b): same += 1
    else: diff += 1; print("違い", p, k(a), round(a.get("time") or 0, 1), k(b), round(b.get("time") or 0, 1))
print("問", len(ps), "解けて同じ", same, "両方時間切れ", tl, "違い", diff)

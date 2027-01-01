"""正味: 締まりの出た問題で、CONGFIX なし・ありの前処理の後の大きさ (行・残った列・自由な列) を比べる: python3 net.py 版の場所 並列 → net.jsonl。前処理だけ (1T、種 1)。"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; pkg, par = sys.argv[1:3]
P = [r["problem"] for r in map(json.loads, open(D / "count_c1.jsonl")) if any(c[2] + c[3] + c[5] or c[6] for c in r["calls"])]
def one(p):
    r = dict(problem=p)
    for a in "01":
        f = tempfile.mktemp(prefix=f"net_{p}_"); env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=pkg, ENOMOTO_MIP_CONGFIX=a, ENOMOTO_MIP_DIAG_PREDUMP=f)
        subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=env, capture_output=True, cwd="/")
        assert os.path.exists(f), (p, a, "前処理の書き出しがない"); L = open(f).read().splitlines(); h = next(l for l in L if l.startswith("H"))
        C = [l.split() for l in L if l.startswith("C ")]; assert C or h.split()[1] != "reduced", h
        r[a] = dict(h=h, free=sum(c[6] == "1" and float(c[4]) != float(c[5]) for c in C), bnd=hash(tuple((float(c[4]) + 0.0, float(c[5]) + 0.0, c[6]) for c in C))); os.unlink(f)
    r["same"] = r["0"] == r["1"] or (r["0"]["free"], r["0"]["bnd"], r["0"]["h"].split()[1:5]) == (r["1"]["free"], r["1"]["bnd"], r["1"]["h"].split()[1:5]); return r
with ThreadPoolExecutor(int(par)) as ex: R = list(ex.map(one, P))
open(D / "net.jsonl", "w").write("\n".join(map(json.dumps, R)) + "\n")
for r in R: print("同じ" if r["same"] else "違う", r["problem"], r["0"]["h"], r["0"]["free"], "→", r["1"]["h"], r["1"]["free"])

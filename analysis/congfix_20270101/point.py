"""最適解の点の照合: python3 point.py 版の場所 解の置き場 (<問題>.txt、列の順の値) 並列 → point.jsonl。締まりの出た問題の前処理で、締める前の問題で実行可能な既知の解が、締めた後も実行可能か (`ENOMOTO_MIP_CONGFIX_CHECK`)。ENOMOTO_MIP_REORDER=0。"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; pkg, sol, par = sys.argv[1:4]
P = [r["problem"] for r in map(json.loads, open(D / "count_c1.jsonl")) if any(c[2] + c[3] + c[5] or c[6] for c in r["calls"])]
def one(p):
    s = Path(sol).resolve() / f"{p}.txt"
    if not s.exists(): return dict(problem=p, none=True)
    f = tempfile.mktemp(prefix=f"pt_{p}_"); env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=pkg, ENOMOTO_MIP_CONGFIX="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_CONGFIX_CHECK=str(s), ENOMOTO_MIP_DIAG_PREDUMP=f)
    q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=env, capture_output=True, text=True, errors="replace", cwd="/"); os.path.exists(f) and os.unlink(f)
    return dict(problem=p, calls=re.findall(r"CONGFIX_CHECK: (\w+ \S+ 締めた \d+ 破る \d+ 列 \S+)", q.stderr + q.stdout))
with ThreadPoolExecutor(int(par)) as ex: R = list(ex.map(one, P))
open(D / "point.jsonl", "w").write("\n".join(json.dumps(r, ensure_ascii=False) for r in R) + "\n"); A = [c.split()[1] for r in R for c in r.get("calls", [])]
print("問題", len(R), "解なし", [r["problem"] for r in R if r.get("none")], {k: A.count(k) for k in set(A)}); print("入口で残ったのが 1 度もない:", [r["problem"] for r in R if not any("残った" in c for c in r.get("calls", []))]); print("点が破る締めのある呼び出し:", [(r["problem"], c) for r in R for c in r.get("calls", []) if " 破る 0 " not in c]); print("失った:", [r for r in R if any("失った" in c for c in r.get("calls", []))])

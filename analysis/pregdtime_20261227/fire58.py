"""P58 を pge で 1T・300 秒解き、pge が働いた回数 (サブ MIP・再スタートの前処理を含む) を数える: python3 fire58.py <版> <並列>。
0 回なら、どの分岐も通っていないので道筋は既定と同じ (結果 fire58.jsonl)"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]
E8 = {"gfd-schedulen180f7d50m30k18", "neos-3216931-puriri", "neos-3656078-kumeu", "neos-4722843-widden", "piperout-08", "app1-1", "mzzv42z", "square47"}
P = [p for p in sorted({r["p"].split("__")[0] for r in map(json.loads, open(D / "pre.jsonl"))}) if p not in E8]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[1], ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_PREGD="pge")
def run(p):
    q = subprocess.Popen([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    n = s = 0; r = {}
    for l in q.stdout:
        if "equivalent pairs before returning" in l: n += 1; s += "without" in l
        if l.startswith("{") and '"status"' in l: r = json.loads(l)
    q.wait(); return dict(p=p, fired=n, status=r.get("status"), nodes=r.get("nodes"), time=r.get("time"), obj=r.get("objective"))
with ThreadPoolExecutor(int(sys.argv[2])) as ex, open(D / "fire58.jsonl", "w") as g:
    for r in ex.map(run, P): g.write(json.dumps(r) + "\n"); g.flush(); print(r["p"], r["fired"], r["status"], r["nodes"], flush=True) if r["fired"] or r["status"] not in ("optimal", "infeasible") else None
print("問題", len(P))

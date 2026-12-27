"""P58 を既定と pge で 1T・300 秒解き、pge が働いた回数を数え、解けた問題の節点数・目的値を比べる: python3 fire58.py <版> <並列>。済みは飛ばす (結果 fire58.jsonl)。
版は `prr_early_return` の入口で `PGECOUNT submip=…` をいつも印字する計測用のもの。ふつうの版の印字は verbose のときだけで、サブ MIP の分が見えない。
0 回なら、どの分岐も通っていないので道筋は既定と同じ。既定は、pge が解けた問題だけ流す"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; O = D / "fire58.jsonl"
P = sorted({j[0].split("__")[0] for j in json.load(open(M / "analysis/frac_20261226/jobs_oq_t1.json"))})
done = {(r["p"], r["a"]): r for r in map(json.loads, open(O))} if O.exists() else {}
def one(p, a):
    if (p, a) in done: return done[p, a]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=sys.argv[1], ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_PREGD=a)
    q = subprocess.Popen([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    n = s = 0; r = {}
    for l in q.stdout:
        if "PGECOUNT" in l: n += 1; s += "submip=true" in l or "verbose=false" in l
        if l.startswith("{") and '"status"' in l: r = json.loads(l)
    q.wait(); r = dict(p=p, a=a, fired=n, sub=s, status=r.get("status"), nodes=r.get("nodes"), time=r.get("time"), obj=r.get("objective"))
    open(O, "a").write(json.dumps(r) + "\n"); return r
def run(p):
    e = one(p, "pge"); return e, one(p, "pg") if e["status"] == "optimal" else None
fired = differ = same = 0
with ThreadPoolExecutor(int(sys.argv[2])) as ex:
    for e, d in ex.map(run, P):
        x = d is not None and any(e[k] != d[k] for k in ("status", "nodes", "obj"))
        fired += e["fired"] > 0; differ += x; same += d is not None and not x
        if e["fired"] or x or d is None: print(e["p"], "働いた", e["fired"], "うちサブ", e["sub"], e["status"], "節点", e["nodes"], "既定", d and (d["status"], d["nodes"]), "秒", e["time"], d and d["time"], flush=True)
print("問題", len(P), "働いた", fired, "節点数・目的値が同じ", same, "違う", differ)

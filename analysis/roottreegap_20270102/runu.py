"""解の値から出した上下限を前処理に入れる既存のスイッチ (ENOMOTO_MIP_OBJUB の p) を木まで: python3 runu.py <種,…> <秒> → utree.jsonl。最適値は渡さない。1T を 4 本並べ。
腕: def (kql3h)、pk (kpql3h = 縮みが見合うときだけ)、pa (apql3h = 解があればいつも)、nan (ENOMOTO_RTG_INFT=ico = 大域の締めで無限の側も採る)。"""
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from common import *; from shape import pct
SEED, TL = sys.argv[1].split(","), sys.argv[2]; W = Path("/home/user/es_rtgd"); O = D / "utree.jsonl"; A = {"def": {}, "pk": {"ENOMOTO_MIP_OBJUB": "kpql3h"}, "pa": {"ENOMOTO_MIP_OBJUB": "apql3h"}, "nan": {"ENOMOTO_RTG_INFT": "ico"}}
P = os.environ["RTG_P"].split(",") if "RTG_P" in os.environ else ["neos-5195221-niemur", "blp-ic98", "supportcase42", "lotsize"]; done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(O))} if O.exists() else set()
def one(t):
    p, s, a = t
    v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_THREADS": "1"} | A[a]
    L = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"], env=v, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
    gzip.open(D / "logs" / f"utree_{short(p)}_{a}_{s}.log.gz", "wt").write(L[:1500000] + "\n" + L[-1500000:]); j = next((json.loads(l) for l in reversed(L.splitlines()) if l.startswith("{")), {}); b, o = j.get("bound"), j.get("objective"); g = None if b is None or o is None else 100 * abs(o - b) / max(abs(o), 1e-10); ob = [l[:260] for l in L.splitlines() if "OBJUB" in l][:4]
    r = dict(problem=p, seed=s, arm=a, tl=TL, status=j.get("status"), bound=b, root=j.get("root_bound"), obj=o, gap=g, nodes=j.get("nodes"), time=j.get("time"), objub=ob); open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    print(short(p), s, a, r["status"], None if b is None else f"{pct(p, b):.1f}%", o, "隙間", None if g is None else round(g, 3), r["nodes"], round(r["time"] or 0), ob[:1], flush=True)
J = [(p, s, x) for k, s in enumerate(SEED) for i, p in enumerate(P) for x in (list(A)[(i + k) % 4:] + list(A)[:(i + k) % 4]) if (p, s, x) not in done]
with ThreadPoolExecutor(4) as ex: list(ex.map(one, J))

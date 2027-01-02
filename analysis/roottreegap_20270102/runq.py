"""腕の比べ (本体の版): python3 runq.py <出力.jsonl> <python/ の置き場> <T> <種,…> <秒> <腕=NAME=値[,NAME=値];…> (問題は RTG_P)。1T は 4 本並べ、4T は 1 本ずつ。腕の順は組ごとに入れ替える。済みは飛ばす。"""
import gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
O, PY, T, SEED, TL = D / sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(","), sys.argv[5]; A = {a.split("=", 1)[0]: dict(x.split("=", 1) for x in a.split("=", 1)[1].split(",") if x) for a in sys.argv[6].split(";")}
P = os.environ["RTG_P"].split(","); done = {(r["problem"], r["seed"], r["arm"], r["T"]) for r in map(json.loads, open(O))} if O.exists() else set()
def one(t):
    p, s, a = t; v = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": PY, "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_THREADS": T} | A[a]
    L = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", T], env=v, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
    gzip.open(D / "logs" / f"{O.stem}_{short(p)}_{a}_{s}_t{T}.log.gz", "wt").write(L[:500000] + "\n" + L[-500000:]); j = next((json.loads(l) for l in reversed(L.splitlines()) if l.startswith("{")), {}); b, o = j.get("bound"), j.get("objective"); g = None if b is None or o is None else 100 * abs(o - b) / max(abs(o), 1e-10); f = [int(x) for x in re.findall(r"INFTIGHT: (\d+)", L)]; ob = [l[:220] for l in L.splitlines() if "OBJUB:" in l][:3]
    r = dict(problem=p, seed=s, arm=a, T=T, tl=TL, status=j.get("status"), bound=b, obj=o, gap=g, nodes=j.get("nodes"), time=j.get("time"), fire=max(f, default=0), objub=ob); open(O, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(short(p), s, a, f"{T}T", r["status"], b, o, "隙間", None if g is None else round(g, 3), r["nodes"], round(r["time"] or 0, 1), "発火", r["fire"], flush=True)
J = [(p, s, x) for k, s in enumerate(SEED) for i, p in enumerate(P) for x in (list(A)[(i + k) % len(A):] + list(A)[:(i + k) % len(A)]) if (p, s, x, T) not in done]
with ThreadPoolExecutor(4 if T == "1" else 1) as ex: list(ex.map(one, J))

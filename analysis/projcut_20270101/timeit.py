"""射影の秒 (直列、1T)。python3 timeit.py <置き場>。問題ごとに 1 回目の書き出しで、分解・候補 1 回分の射影 (ノルム・目的との余弦・候補どうしの内積) を 3 回測って中央値。"""
import glob, json, os, sys, time
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from lib import Dump, Proj, Sel, gram
S = sys.argv[1]; dump = {r["problem"]: r for r in map(json.loads, open("dump.jsonl"))}; t_all = time.time(); out = open("time.jsonl", "w")
for p in sorted(dump):
    f = sorted(glob.glob(glob.escape(f"{S}/{p}") + "_[0-9][0-9][0-9].bin"))
    if not f: continue
    d = Dump(f[0][:-4])
    if not len(d.eq) or d.nc > 5000 or d.nc < 2: continue
    a, b, c = [], [], []
    for _ in range(3 if time.time() - t_all < 90 else 1):
        t = time.perf_counter(); P = Proj(d.A, d.eq, d.free); a.append(time.perf_counter() - t); t = time.perf_counter(); gram(d, P); b.append(time.perf_counter() - t)
        t = time.perf_counter(); C = d.C[:d.nc]; C @ C.T; c.append(time.perf_counter() - t)
    out.write(json.dumps(dict(problem=p, neq=len(d.eq), n=d.n, ncand=d.nc, lu=int(P.lu.L.nnz) if P.ne else 0, fac=float(np.median(a)), proj=float(np.median(b)), raw=float(np.median(c)), root=dump[p]["secs"], rounds=dump[p]["ndump"])) + "\n"); out.flush()

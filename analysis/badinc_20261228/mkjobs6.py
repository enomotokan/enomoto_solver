"""bc の確かめの作業表 (README 6 節)。jobs_f<列>.json = neos-848589 の 5 組 (1T・600 秒)、jobs_p58b_<並び>_<列>.json = P58 (1T・60 秒)。腕は def・bc、順は組ごとに入れ替える"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; C = MAIN / ".miplib_cache"
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
def path(p, q):
    if q == "x1": return p
    d = C / "perm" / f"{p}_{q}.mps"
    if not d.exists(): subprocess.run([sys.executable, "-I", str(MAIN / "analysis/frac_20261226/permute_mps.py"), str(rb.fetch(p, C)), str(d), q[1]], check=True)
    return str(d)
E = {"ENOMOTO_MIP_DEBUG_RHSTAT": "1"}
def pair(p, q, s, t, name, n):
    k = n % 2; A = ["def", "bc"]
    return [[path(p, q), "ours", s, t, f"{name}{a}_{q}", {**E, **({} if a == "def" else {"ENOMOTO_MIP_BADINC": a})}] for a in A[k:] + A[:k]]
F = [[], [], []]
for n, (q, s) in enumerate((("x1", 3), ("x1", 4), ("x1", 5), ("q1", 1), ("q2", 1))): F[n % 3] += pair("neos-848589", q, s, 600.0, "f6", n)
for i, c in enumerate(F): json.dump(c, open(D / f"jobs_f{i}.json", "w"))
for q in ("x1", "q1", "q2"):
    cols = [[], [], []]
    for n, p in enumerate(json.load(open(MAIN / "analysis/lcggain_20261208/p58.json"))): cols[n % 3] += pair(p, q, 1, 60.0, "p58b", n)
    for i, c in enumerate(cols): json.dump(c, open(D / f"jobs_p58b_{q}_{i}.json", "w"))

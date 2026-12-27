"""1 節 (調べ) の作業表。1T は 3 列を並べ、4T は 1 列だけで回す。puriri の SCIPGATE=os (既定) と =0 は同じ列で続けて先に。
python3 mkjobs.py → jobs_a0〜a2.json (1T)・jobs_t4.json (4T)。診断の札は道筋を変えないもの (RHSTAT・SUBMIP_VERBOSE) だけ"""
import json
from pathlib import Path
D = Path(__file__).parent; G = {"ENOMOTO_MIP_DEBUG_RHSTAT": "1"}
j = lambda p, a, e, t: [p, "ours", 1, 600.0, f"{a}_t{t}", {**G, **e, **({} if t == 1 else {"THREADS": t})}]
PU, SG = "neos-3216931-puriri", {"ENOMOTO_MIP_SCIPGATE": "0"}
A = [[j(PU, "def", {}, 1), j(PU, "sg0", SG, 1), j("brazil3", "def", {}, 1)],
     [j("academictimetablesmall", "def", {}, 1), j("nexp-150-20-8-5", "def", {}, 1), j("satellites2-40", "def", {}, 1)],
     [j("s250r10", "def", {}, 1), j("neos-848589", "def", {}, 1)]]
for i, a in enumerate(A): json.dump(a, open(D / f"jobs_a{i}.json", "w"))
T = [j(PU, "sg0", SG, 4), j(PU, "def", {}, 4)] + [j(p, "def", {}, 4) for p in ("academictimetablesmall", "nexp-150-20-8-5", "s250r10", "neos-848589", "satellites2-40", "brazil3")]
json.dump(T, open(D / "jobs_t4.json", "w"))

"""BADINC の 3 回目 (r・s を足した版) の作業表。1T・600 秒・種 1・2。同じ (問題, 種) の腕は続けて、順は入れ替える"""
import json
from pathlib import Path
D = Path(__file__).parent; G = {"ENOMOTO_MIP_DEBUG_RHSTAT": "1"}
j = lambda p, s, a: [p, "ours", s, 600.0, f"{a}3_t1", {**G, **({} if a == "def" else {"ENOMOTO_MIP_BADINC": a})}]
PU, BR, NX, AC, SA, N8 = "neos-3216931-puriri", "brazil3", "nexp-150-20-8-5", "academictimetablesmall", "satellites2-40", "neos-848589"
X = "blnchrs"
A = [[j(NX, 1, X), j(NX, 2, "def"), j(NX, 2, X), j(PU, 1, X), j(PU, 2, X), j(PU, 2, "def")],
     [j(SA, 1, X), j(SA, 2, "def"), j(SA, 2, X), j(BR, 1, X), j(BR, 2, X), j(BR, 2, "def")],
     [j(N8, 1, X), j(N8, 2, "def"), j(N8, 2, X), j(AC, 1, X), j(AC, 2, X), j(AC, 2, "def")]]
for i, a in enumerate(A): json.dump(a, open(D / f"jobs_c{i}.json", "w"))

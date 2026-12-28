"""3 節 (試作 BADINC の 1 回目) の作業表。1T・600 秒・種 1 を 3 列で。nexp の def は、札なしの道筋が元の版 (jobs_a1) と同じかの確かめ"""
import json
from pathlib import Path
D = Path(__file__).parent; G = {"ENOMOTO_MIP_DEBUG_RHSTAT": "1"}
j = lambda p, a: [p, "ours", 1, 600.0, f"{a}1_t1", {**G, **({} if a == "def" else {"ENOMOTO_MIP_BADINC": a})}]
PU, BR, NX, AC, SA, N8 = "neos-3216931-puriri", "brazil3", "nexp-150-20-8-5", "academictimetablesmall", "satellites2-40", "neos-848589"
A = [[j(PU, "bl"), j(PU, "blnc"), j(PU, "blc"), j(BR, "blnc"), j(BR, "bl"), j(BR, "blc")],
     [j(NX, "blc"), j(NX, "def"), j(NX, "bl"), j(NX, "blnc"), j(AC, "bl"), j(AC, "blnc")],
     [j(SA, "bl"), j(SA, "blnc"), j(SA, "blc"), j(N8, "blnc"), j(N8, "bl"), j(N8, "blc")]]
for i, a in enumerate(A): json.dump(a, open(D / f"jobs_b{i}.json", "w"))

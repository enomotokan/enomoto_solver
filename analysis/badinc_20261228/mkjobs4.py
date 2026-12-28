"""BADINC の 4 回目 (木の ALNS-CP の g・t だけ。根の b・c は付けない) の作業表。1T・600 秒、腕は def・g・gt。neos-848589 は木の ALNS-CP が数回しか
回らないので外す。同じ (問題, 種) の腕は続けて、順は入れ替える。種ごとに jobs_d<種>_<列>.json"""
import json
from pathlib import Path
D = Path(__file__).parent; G = {"ENOMOTO_MIP_DEBUG_RHSTAT": "1"}
j = lambda p, s, a: [p, "ours", s, 600.0, f"{a}4_t1", {**G, **({} if a == "def" else {"ENOMOTO_MIP_BADINC": a})}]
PU, BR, NX, AC, SA = "neos-3216931-puriri", "brazil3", "nexp-150-20-8-5", "academictimetablesmall", "satellites2-40"
for s in (1, 2, 3):
    C = [[], [], []]
    for i, p in enumerate((BR, NX, AC, PU, SA)):
        a = ["def", "g", "gt"]; k = (i + s) % 3; C[i % 3] += [j(p, s, x) for x in a[k:] + a[:k]]
    for i, a in enumerate(C): json.dump(a, open(D / f"jobs_d{s}_{i}.json", "w"))

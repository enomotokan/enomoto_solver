"""候補 AB の小さな腕の比べ (整数列の締めが LP の解を切った 4 問、half 0.15・def・dbl 0.6 × 種 1〜3、1T・300 秒、直列)。python3 mkarm.py"""
import json
from pathlib import Path
A = {"AB_def": {}, "AB_half": {"ENOMOTO_T_MIP_S3PROP_CONT_FRAC": "0.15"}, "AB_dbl": {"ENOMOTO_T_MIP_S3PROP_CONT_FRAC": "0.6"}}
json.dump([[p, "ours", s, 300, t, e] for s in (1, 2, 3) for p in ("noswot", "ran14x18-disj-8", "timtab1", "neos-1456979") for t, e in A.items()], open(Path(__file__).resolve().parent / "jobs_arm.json", "w"))

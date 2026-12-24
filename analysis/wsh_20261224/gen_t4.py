"""4T の本計測の作業表 (0 / WS / WShb、種 1〜3、300 秒)。python3 gen_t4.py
- 版: 1cab956e30 + diag_cand3_wshb.patch (a7d6801361 の solver.rs の差分 = WShb と、4 つの判断を出す診断)。どの腕も ENOMOTO_MIP_DIAG_CAND3=1。
- 問題: selected.json の t4 (1T か 4T の選びで判断が分かれた問題)。
- 同じ (問題, 種) の 3 腕を続けて直列、腕の順は (問題, 種) ごとにずらす。種 2 は JJTM (jobs_t4_s2.json)、種 1・3 は FKBv (jobs_t4_s13.json)。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
P = json.load(open(D / "selected.json"))["t4"]
A = {"0": {"ENOMOTO_MIP_RR2FIX": "0"}, "WS": {}, "WShb": {"ENOMOTO_MIP_RR2FIX": "WShb"}}
G = {"ENOMOTO_MIP_DIAG_CAND3": "1", "THREADS": 4}
def jobs(seeds):
    J = []; k = 0; arms = list(A)
    for s in seeds:
        for p in P:
            r = k % 3; k += 1
            for a in arms[r:] + arms[:r]: J.append([p, "ours", s, 300, f"wsh_{a}_t4", dict(A[a], **G)])
    return J
for name, seeds in (("s2", (2,)), ("s13", (1, 3))):
    J = jobs(seeds); json.dump(J, open(D / f"jobs_t4_{name}.json", "w")); print(name, len(J))

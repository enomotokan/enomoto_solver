"""候補 w・h の本計測の作業表 (HEAD5 の指示 2026-12-24 00:41 UTC: 選びの計測は省き、GU3W の works.json の働く問題で直接回す)。python3 gen.py
- 働く問題: ../essence_20261224/works.json の "w" (13 問)・"h" (15 問)。選び方は ../essence_20261224/README.md §1.1 (oneback の 1T で道筋が動いた問題 + tonight4 の種 3・4 で新しく動いた 6 問)。
- 腕 (札 es_{腕}、essence と同じ): A・B = 土台 (tonight4 の pre_env.json)、w = 土台から RR2FIX=0 を外す (既定 WS)、h = 土台から RHDIVE=o を外す (既定 s)。
- 問題ごとに A・B と、働く候補の腕。どの腕も診断 ENOMOTO_MIP_DIAG_CAND=1 つき (diag_cand.patch)。
- 4T (run_dc_t4.py)・300 秒。種 6・7・8 を先に、9・10 を後に。同じ (問題, 種) の全腕を続けて回し、腕の順は (問題, 種) ごとにずらす (essence の gen.py の jobs() と同じ)。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
W = json.load(open(A / "essence_20261224/works.json"))
PRE = json.load(open(A / "tonight4_20261223/pre_env.json"))
DG = {"ENOMOTO_MIP_DIAG_CAND": "1"}
ENV = {"A": dict(PRE, **DG), "B": dict(PRE, **DG),
       "w": dict({k: v for k, v in PRE.items() if k != "ENOMOTO_MIP_RR2FIX"}, **DG),
       "h": dict({k: v for k, v in PRE.items() if k != "ENOMOTO_MIP_RHDIVE"}, **DG)}
P = sorted(set(W["w"]) | set(W["h"]))
def arms(p): return ["A", "B"] + [c for c in "wh" if p in W[c]]
def jobs(seeds):
    J = []; k = 0
    for s in seeds:
        for p in P:
            a = arms(p); r = k % len(a); k += 1
            for x in a[r:] + a[:r]: J.append([p, "ours", s, 300, f"es_{x}", ENV[x]])
    return J
for tag, seeds in (("s678", (6, 7, 8)), ("s910", (9, 10))):
    J = jobs(seeds); json.dump(J, open(D / f"jobs_wh_{tag}.json", "w")); print(tag, len(J))
print(len(P), "問", P)

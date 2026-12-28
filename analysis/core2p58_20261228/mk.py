"""仕事を作る。python3 mk.py x1 → jobs_x1.json (58 問 × 既定・1eh)。python3 mk.py q → 役が作られた問題 (x1 のログに「CORE2: start」) だけの jobs_q.json (q1・q2、両腕 REORDER=0)。
同じ (問題, 並び) の 2 腕は続けて置き、順は 1 組ごとに入れ替える"""
import gzip, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; C = MAIN / ".miplib_cache"; P = json.load(open(MAIN / "analysis/lcggain_20261208/p58.json")); J = []
made = lambda p: "MIP: CORE2: start" in gzip.open(D / f"logs/c2_1eh_x1_{p}_s1_ours.log.gz", "rt").read()
if sys.argv[1] == "q": S = [p for p in P if made(p)]; print("役が作られた", len(S), S)
k = 0
for q in (["x1"] if sys.argv[1] == "x1" else ["q1", "q2"]):
    for p in P if q == "x1" else S:
        f = C / f"{p}.mps" if q == "x1" else C / "perm" / f"{p}_{q}.mps"; assert f.exists(), f
        b = {"THREADS": "4", **({} if q == "x1" else {"ENOMOTO_MIP_REORDER": "0"})}; A = [("def", b), ("1eh", {**b, "ENOMOTO_MIP_CORE2": "1eh"})]; k += 1
        J += [[str(f), "ours", 1, 300.0, f"c2_{a}_{q}", e] for a, e in (A if k % 2 else A[::-1])]
json.dump(J, open(D / f"jobs_{sys.argv[1]}.json", "w")); print(len(J), "走")

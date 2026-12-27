"""診断 RANKDIAG の走: python3 mk_rank.py 並べ替えた mps の置き場 -> jobs_rank1.json (1T)・jobs_rank4.json (4T)。
t の得・害の問題と mushroom-best × 並び (元・q1・q2) × 腕 (既定・t なし)、種 1、600 秒。数え上げだけ (並列に走らせてよい。秒は使わない)"""
import json, sys
P = ["neos-911970", "30n20b8", "roll3000", "rout", "misc07", "neos5", "mushroom-best"]
A = [("rank_def", {}), ("rank_not", {"ENOMOTO_MIP_RMB5": "wbsgcqe"})]
for th in (1, 4):
    J = [[m, "ours", 1, 600, f"{t}_t{th}", {"THREADS": str(th), "ENOMOTO_MIP_RANKDIAG": "1", **e}]
         for p in P for m in (p, f"{sys.argv[1]}/{p}_q1.mps", f"{sys.argv[1]}/{p}_q2.mps") for t, e in A]
    json.dump(J, open(f"jobs_rank{th}.json", "w")); print(len(J))

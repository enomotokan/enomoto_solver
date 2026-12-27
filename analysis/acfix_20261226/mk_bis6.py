"""並べ替えた mushroom-best (analysis/frac_20261226/permute_mps.py、並べ替え 1・2) で、既定と RMB5 の t なしを 4T 種 1〜3 で比べる。
python3 mk_bis6.py 並べ替えた mps の置き場 -> jobs_bis6.json (同じ並べ替え・種の腕は続けて)"""
import json, sys
J = []
for q in (1, 2):
    for s in (1, 2, 3):
        a = [("bis_def_t4", {}), ("rmb-t_t4", {"ENOMOTO_MIP_RMB5": "wbsgcqe"})]
        for tag, e in (a if (q + s) % 2 else a[::-1]):
            J.append([f"{sys.argv[1]}/mushroom-best_q{q}.mps", "ours", s, 600, tag, {"THREADS": "4", **e}])
json.dump(J, open("jobs_bis6.json", "w")); print(len(J))

"""RMB5 の p (w0^(1-r)) の確かめ。既定・t なし・p の 3 腕を同じ (問題, 種) で続けて。
python3 mk_p.py 並べ替えた mushroom-best の置き場 -> jobs_p_mb4.json (4T、最初の形の p。いまは書かない: 元の並び 種 1〜5 と並べ替え 1・2 種 1〜3)、mb4b.json (直した p2 と t なしだけ)、
jobs_p_gain{1,4}_s<種>.json (t の得・害が出ていた問題、1T と 4T、種 1〜3、600 秒)"""
import json, sys
A = [("pp_def", {}), ("pp_not", {"ENOMOTO_MIP_RMB5": "wbsgcqe"}), ("pp_p2", {"ENOMOTO_MIP_RMB5": "wpbsgcqe"})]
def grp(ps, ss, th):
    J = []
    for s in ss:
        for i, p in enumerate(ps):
            k = (s + i) % 3
            for t, e in A[k:] + A[:k]:
                J.append([p, "ours", s, 600, f"{t}_t{th}", {"THREADS": str(th), **e}])
    return J
q = [f"{sys.argv[1]}/mushroom-best_q{i}.mps" for i in (1, 2)]
out = {"mb4": grp(["mushroom-best"], range(1, 6), 4) + grp(q, (1, 2, 3), 4)}
g = ["ns1208400", "30n20b8", "rout", "neos-911970", "roll3000", "misc07", "neos5"]
for th in (1, 4):
    for s in (1, 2, 3): out[f"gain{th}_s{s}"] = grp(g, (s,), th)
out["mb4b"] = [j for j in out["mb4"] if "def" not in j[4]]
del out["mb4"]
for k, v in out.items(): json.dump(v, open(f"jobs_p_{k}.json", "w")); print(k, len(v))

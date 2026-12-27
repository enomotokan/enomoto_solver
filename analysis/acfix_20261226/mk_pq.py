"""t の得・害の 7 問を行・列で並べ替え (analysis/frac_20261226/permute_mps.py、並べ替え 1・2)、既定・t なし・直した p を 1T 種 1 で比べる。
python3 mk_pq.py 置き場 -> 無ければ並べ替えた mps を作り、jobs_pq1.json を書く"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1]); H = Path(__file__).resolve().parent
A = [("pp_def", {}), ("pp_not", {"ENOMOTO_MIP_RMB5": "wbsgcqe"}), ("pp_p2", {"ENOMOTO_MIP_RMB5": "wpbsgcqe"})]
P = ["neos-911970", "30n20b8", "roll3000", "rout", "misc07", "neos5", "ns1208400"]
J = []
for q in (1, 2):
    for i, p in enumerate(P):
        m = D / f"{p}_q{q}.mps"
        if not m.exists(): subprocess.run([sys.executable, "-I", H.parent / "frac_20261226/permute_mps.py", H.parents[1] / f".miplib_cache/{p}.mps", m, str(q)], check=True)
        k = (q + i) % 3
        for t, e in A[k:] + A[:k]: J.append([str(m), "ours", 1, 600, f"{t}_t1", {"THREADS": "1", **e}])
json.dump(J, open(H / "jobs_pq1.json", "w")); print(len(J))

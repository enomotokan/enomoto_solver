"""P58 で既定と今の acd (ENOMOTO_MIP_HO4_ACFIX=df) を比べる対の表を作る (HEAD5 2026-12-28)。元の並びと並べ替え q1・q2 (permute_mps.py の種 1・2)、種 1。
python3 mk_p58_acd.py -> .miplib_cache/perm_p58/<問題>_q<k>.mps を作り、pairs_p58acd_t<4|1>_<x1|q>.json (4T 300 秒・1T 60 秒) を書く。q の対は両腕とも REORDER=0。
対の順は並び (×1 → q1 → q2) ごとに問題を並べる (途中で止まっても並びごとに比べられる)"""
import json, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent; M = H.parents[1]; D = M / ".miplib_cache/perm_p58"; D.mkdir(exist_ok=True)
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
P = sorted({j[0] for f in ("jobs_pc_0.json", "jobs_pc_1.json", "jobs_pc_2.json") for j in json.load(open(H / f)) if j[4].startswith("p0def")})
Q = {0: {}, 1: {}, 2: {}}
for p in P:
    src = rb.fetch(p, M / ".miplib_cache"); Q[0][p] = p
    for k in (1, 2):
        m = D / f"{p}_q{k}.mps"
        if not m.exists(): subprocess.run([sys.executable, "-I", str(H.parent / "frac_20261226/permute_mps.py"), str(src), str(m), str(k)], check=True)
        Q[k][p] = str(m)
A = [["def", {}], ["acd", {"ENOMOTO_MIP_HO4_ACFIX": "df"}]]
# 既定の REORDER=h は混ぜた並び q1・q2 を同じ並びへ戻すので、q の走だけ両腕とも ENOMOTO_MIP_REORDER=0 (HEAD5 の注意 2026-12-28、×1 は既定のまま)
AQ = [[t, {**e, "ENOMOTO_MIP_REORDER": "0"}] for t, e in A]
for th, tl in ((4, 300), (1, 60)):
    json.dump({"tl": tl, "pairs": [[Q[0][p], 1, th] for p in P], "arms": A}, open(H / f"pairs_p58acd_t{th}_x1.json", "w"), indent=1)
    json.dump({"tl": tl, "pairs": [[Q[k][p], 1, th] for k in (1, 2) for p in P], "arms": AQ}, open(H / f"pairs_p58acd_t{th}_q.json", "w"), indent=1)
print("問題", len(P))

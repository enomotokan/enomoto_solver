"""選別外で片方だけ解けた 4 問 (satellites2-60-fs・app1-2・ns1952667・bab5) を、並べ替え q1・q2 (permute_mps.py の種 1・2) と
別の種 (種 3、×1) で、4T・600 秒の既定 / acd (ENOMOTO_MIP_HO4_ACFIX=df) の対にする (HEAD5 2026-12-28)。
python3 mk_oos_rep.py -> .miplib_cache/perm_oos/<問題>_q<k>.mps を作り、pairs_oos_rep_q.json (両腕 REORDER=0) と pairs_oos_rep_s3.json、pairs_blicks_df.json を書く"""
import json, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parent; M = H.parents[1]; D = M / ".miplib_cache/perm_oos"; D.mkdir(exist_ok=True)
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
# bab5 は acd が遅かった側 (得の側だけ測り直すと偏るので足す、HEAD5 2026-12-28)
P = ["satellites2-60-fs", "app1-2", "ns1952667", "bab5"]
Q = {1: {}, 2: {}}
for p in P:
    src = rb.fetch(p, M / ".miplib_cache")
    for k in (1, 2):
        m = D / f"{p}_q{k}.mps"
        if not m.exists(): subprocess.run([sys.executable, "-I", str(H.parent / "frac_20261226/permute_mps.py"), str(src), str(m), str(k)], check=True)
        Q[k][p] = str(m)
A = [["def", {}], ["acd", {"ENOMOTO_MIP_HO4_ACFIX": "df"}]]
# 既定の REORDER=h は混ぜた並びを同じ並びへ戻すので、q の走だけ両腕とも ENOMOTO_MIP_REORDER=0
AQ = [[t, {**e, "ENOMOTO_MIP_REORDER": "0"}] for t, e in A]
json.dump({"tl": 600, "pairs": [[Q[k][p], 1, 4] for k in (1, 2) for p in P], "arms": AQ}, open(H / "pairs_oos_rep_q.json", "w"), indent=1)
json.dump({"tl": 600, "pairs": [[p, 3, 4] for p in P], "arms": A}, open(H / "pairs_oos_rep_s3.json", "w"), indent=1)
# blicks: 選別外の走 (腕 d) で中心の内点法が失敗して 7.9 秒使った。df の f で飛ぶかを、acd 腕 1 走だけで見る
json.dump({"tl": 600, "pairs": [["neos-4966258-blicks", 1, 4]], "arms": [A[1]]}, open(H / "pairs_blicks_df.json", "w"), indent=1)
print("済み")

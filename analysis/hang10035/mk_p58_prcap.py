"""P58 で既定と試作 ENOMOTO_MIP_PRCAP=a を比べる組の表を作る (HEAD5 の頼みの (3)、2026-12-29)。analysis/acfix_20261226/mk_p58_acd.py と同じ形。
元の並びと並べ替え q1・q2 (.miplib_cache/perm_p58/<問題>_q<k>.mps、mk_p58_acd.py が作った物)、種 1。q の組は両腕とも REORDER=0。
python3 mk_p58_prcap.py -> pairs_p58a_t<1|4>_<x1|q>.json (1T 60 秒・4T 300 秒)"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent; M = H.parents[1]; D = M / ".miplib_cache/perm_p58"
P = json.load(open(M / "analysis/lcggain_20261208/p58.json"))
A = [["def", {}], ["a", {"ENOMOTO_MIP_PRCAP": "a"}]]
AQ = [[t, {**e, "ENOMOTO_MIP_REORDER": "0"}] for t, e in A]
for th, tl in ((1, 60), (4, 300)):
    json.dump({"tl": tl, "pairs": [[p, 1, th] for p in P], "arms": A}, open(H / f"pairs_p58a_t{th}_x1.json", "w"), indent=1)
    json.dump({"tl": tl, "pairs": [[str(D / f"{p}_q{k}.mps"), 1, th] for k in (1, 2) for p in P], "arms": AQ}, open(H / f"pairs_p58a_t{th}_q.json", "w"), indent=1)
print("問題", len(P))

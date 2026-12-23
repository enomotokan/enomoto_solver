"""表 b (PRBSIMPLE=fcn + IBYLD=0) を分ける小さな表を作る (HEAD5 の依頼、2026-12-23、GU3W の台で回す)。
python3 gen_bsplit.py
- 問題: mc11・timtab1・swath1・noswot・neos-911970 × 種 1〜3、1T・300 秒、版 80512c86df。
- 腕 (札 bs_{腕}): post = 先端、fcn = PRBSIMPLE=fcn だけ、ib0 = IBYLD=0 だけ、both = 両方戻す。
  同じ (問題, 種) の 4 本を続けて直列に回す。種 1・2 の表 b の値は台が違うので混ぜない。
- 回し方: ../dynparam_20261223/run_dc.py jobs_bsplit.json res_bsplit_GU3W.jsonl <作業木>。集計は ana_bsplit.py。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
ARMS = [("post", {}), ("fcn", {"ENOMOTO_MIP_PRBSIMPLE": "fcn"}), ("ib0", {"ENOMOTO_MIP_IBYLD": "0"}),
        ("both", {"ENOMOTO_MIP_PRBSIMPLE": "fcn", "ENOMOTO_MIP_IBYLD": "0"})]
J = [[p, "ours", s, 300, f"bs_{a}", env] for s in (1, 2, 3)
     for p in ("mc11", "timtab1", "swath1", "noswot", "neos-911970") for a, env in ARMS]
json.dump(J, open(D / "jobs_bsplit.json", "w")); print(len(J))

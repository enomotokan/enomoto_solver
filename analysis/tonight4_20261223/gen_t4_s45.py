"""4T の種 4・5 の追加の作業表を作る (HEAD5 の依頼、2026-12-23、SBQUOT): python3 gen_t4_s45.py
腕・札・環境変数・300 秒は jobs_t4_s3_FKBv.json と同じで、種だけ変える。P58 全問。run_dc_t4.py で回す。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
J3 = json.load(open(D / "jobs_t4_s3_FKBv.json"))
for s in (4, 5):
    J = [[j[0], j[1], s, *j[3:]] for j in J3]
    assert len(J) == 116 and all(J[i][0] == J[i + 1][0] for i in range(0, 116, 2))
    json.dump(J, open(D / f"jobs_t4_s{s}.json", "w"))

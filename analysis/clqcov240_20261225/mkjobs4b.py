# 2 段目を削った順 (HEAD5 12-26): e は =0 と同じなので外して 3 腕。
# まず neos-960392 の種 1〜24、次に拡張の行が大きく増える問題、残りは最後。cryptanalysis の 2 問は外す。
import json
from pathlib import Path
D = Path(__file__).parent
old = json.load(open(D / "jobs_root4.json"))
ARMS = [("c1_1T", "1"), ("c0_1T", "0"), ("k3_1T", "k3")]
BIG = ["savsched1", "sorrell3", "irish-electricity", "neos-3216931-puriri", "momentum1", "ns1760995",
       "physiciansched3-3", "mzzv11", "mzzv42z", "neos8", "roll3000", "physiciansched6-2"]
probs = []
for j in old:
    if j[0] not in probs and j[0] != "neos-960392" or (j[0] == "neos-960392" and j[2] == 1 and j[3] == 300 and j[0] not in probs):
        probs.append(j[0])
SKIP = {"cryptanalysiskb128n5obj14", "cryptanalysiskb128n5obj16"}
rest = [p for p in probs if p not in BIG and p not in SKIP]
jobs = []
for s in range(1, 25):
    for k in range(3):
        t, v = ARMS[(s + k) % 3]
        jobs.append(["neos-960392", "ours", s, 120, t, {"ENOMOTO_MIP_CLQEXT_COVERED": v}])
for i, p in enumerate(BIG + rest):
    for k in range(3):
        t, v = ARMS[(i + k) % 3]
        jobs.append([p, "ours", 1, 300, t, {"ENOMOTO_MIP_CLQEXT_COVERED": v}])
json.dump(jobs, open(D / "jobs_root4b.json", "w"), indent=0)
print(len(jobs), len(BIG), len(rest), [p for p in BIG if p not in probs])

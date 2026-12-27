"""2 段目の作業表 (HEAD5 の 1〜4): cmflsp50・doon・irish × (元の並び種 1・q1 種 1・元の並び種 2・3)。種 2・3 は選別に使っていない。
種 1 は新しい形 (nrp・nrpb) だけ、種 2・3 は既定・ncr も。python3 mkjobs_b.py 並べ替えの置き場 → jobs_b0〜2.json"""
import json, sys
from pathlib import Path
Q = Path(sys.argv[1])
for c, p in enumerate(["cmflsp50-24-8-8", "neos-2746589-doon", "irish-electricity"]):
    J = []
    for k, (v, s, A) in enumerate([(p, 1, ["nrp", "nrpb"]), (p, 2, ["def", "ncr", "nrp", "nrpb"]), (str(Q / f"{p}__q1.mps"), 1, ["nrp", "nrpb"]), (p, 3, ["def", "ncr", "nrp", "nrpb"])]):
        o = (c + k) % len(A)
        for a in A[o:] + A[:o]: J.append([v, "ours", s, 600.0, f"{a}_t1", {} if a == "def" else {"ENOMOTO_MIP_NESTHS": a}])
    json.dump(J, open(Path(__file__).with_name(f"jobs_b{c}.json"), "w"))

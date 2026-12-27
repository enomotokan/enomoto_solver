"""HEAD5 12-26 22:36 の絞り込み。対象は (a) 根で worse が 2 本以上の題、(b) neos-860300・turia・cod105、(c) qiu (DIVEINT)。
段 1 は種 1 だけ。段 2 は、種 1 でどちらかの腕が 120 s 以内に解けた題に種 2・3 を足す。fiball は種 4〜6 を足す。
python3 narrow.py 1|2 で jobs_n1.json / jobs_n2.json を書く (1T、既定と交互、札は C と同じ c1_def / c1_en / c1_di)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
scan = [json.loads(l) for l in open(D / "scan.jsonl")]
P = [r["problem"] for r in scan if r["ae"][0] >= 2] + ["neos-4413714-turia", "cod105", "qiu"]
def jobs(p, seeds):
    arm = ("di", {"ENOMOTO_MIP_DIVEINT": "1"}) if p == "qiu" else ("en", {"ENOMOTO_MIP_SUBA_STOP": "en"})
    J = []
    for s in seeds:
        for tag, ex in ([("def", {}), arm] if s % 2 else [arm, ("def", {})]):
            J.append([p, "ours", s, 120, f"c1_{tag}", ex])
    return J
if sys.argv[1] == "1":
    J = [j for p in P for j in jobs(p, [1])]
else:
    R = [json.loads(l) for l in open(D / "res_c.jsonl")]
    solved = {r["problem"] for r in R if r["seed"] == 1 and r["result"].get("status") == "optimal"}
    J = [j for p in P if p in solved for j in jobs(p, [2, 3])] + jobs("fiball", [4, 5, 6])
json.dump(J, open(D / f"jobs_n{sys.argv[1]}.json", "w")); print(len(J), "jobs")

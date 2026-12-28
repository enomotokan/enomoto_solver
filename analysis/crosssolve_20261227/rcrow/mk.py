"""rcrow_push の手間の時計 (DET1T の Q) の作業表 (../../removeC_20261224/run_s6.py 用): python3 mk.py
ab.json: P58 × (×1・q1・q2)、1T・60 秒・種 1、2 腕を続けて、順は入れ替え (直列で回す)。
par.json: ab の既定で 2 秒以上・時間切れでない ×1 の問題を、2 腕 × 3 回、8 並列・600 秒 (par の引数で ab の結果を渡す)。
idle.json: 同じ問題を直列でもう 2 回 (空いた台どうしの一致)。"""
import json, random, sys
from pathlib import Path
R = Path(__file__).resolve().parents[3]; D = Path(__file__).resolve().parent
Q = {"def": {}, "q": {"ENOMOTO_MIP_DET1T": "onilkWPFGRJQ"}}
if len(sys.argv) == 1:
    P = list(dict.fromkeys(x[0] for x in json.load(open(R / "analysis/frac_20261226/jobs_qstd_t1.json"))))
    J = [[p, 1, 60, f"rc_{a}", dict({"THREADS": 1}, **Q[a])] for i, p in enumerate(P) for a in (("def", "q") if (i // 3 + i) % 2 else ("q", "def"))]
    json.dump(J, open(D / "ab.json", "w")); print(len(J))
else:
    T = {}
    for r in map(json.loads, open(sys.argv[1])): T[r["tag"], r["problem"]] = r["result"]
    P = [p for (t, p), r in T.items() if t == "rc_def" and "__" not in p and r["status"].lower() == "optimal" and r["time"] >= 2]
    for n, reps, tl in (("idle", 2, 600), ("par", 3, 600)):
        J = [[p, 1, tl, f"{n}{k}_{a}", dict({"THREADS": 1}, **Q[a])] for k in range(reps) for i, p in enumerate(P) for a in (("def", "q") if (i + k) % 2 else ("q", "def"))]
        if n == "par": random.Random(1).shuffle(J)
        json.dump(J, open(D / f"{n}.json", "w")); print(n, len(P), len(J))

"""P58 × (×1・q1・q2) を腕ごとに交互に直列で回す作業表を作る (../removeC_20261224/run_s6.py 用)。
python3 mkjobs.py <先.json> <種,...> <秒> <スレッド> <腕,...> [問題,...]。腕は def (既定)・a (SUBCONT=1 と同じ)。d・dt は thread_form_dt.patch の形。問題ごとに腕の順を回して入れ替える。"""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
out, seeds, tl, th, arms = sys.argv[1], [int(s) for s in sys.argv[2].split(",")], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5].split(",")
P = sys.argv[6].split(",") if len(sys.argv) > 6 else list(dict.fromkeys(x[0] for x in json.load(open(R / "analysis/frac_20261226/jobs_qstd_t1.json"))))
J = []
for s in seeds:
    for i, p in enumerate(P):
        k = (i // 3 + i + s) % len(arms)
        for a in arms[k:] + arms[:k]:
            J.append([p, s, tl, f"sc_{a}_t{th}", dict({"THREADS": th}, **({} if a == "def" else {"ENOMOTO_MIP_SUBCONT": a}))])
json.dump(J, open(out, "w")); print(len(J))

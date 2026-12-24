"""根のカットの時間の割合 0.1 (既定) と 0.5 の比べの作業表 (HEAD5 の依頼 12-24)。
python3 mkjobs_frac.py <出力.json> <問題...>
腕は続けて (対は同じ (問題, 種) を続ける)。順は 300 秒の種 1 を全問 → 種 2 → 種 3 → 600 秒の種 1 (途中でも全問の対が読めるように)。"""
import json, sys
H = {"ENOMOTO_T_MIP_CUT_TIME_FRAC": "0.5"}; J = []
for tl, sd in ((300, 1), (300, 2), (300, 3), (600, 1)):
    x = "" if tl == 300 else "6"
    for p in sys.argv[2:]: J += [[f"tf{x}_d", p, "ours", sd, tl, {}], [f"tf{x}_h", p, "ours", sd, tl, H]]
json.dump(J, open(sys.argv[1], "w"), indent=0); print(len(J), "走", round(sum(j[4] for j in J) / 3600, 1), "時間")

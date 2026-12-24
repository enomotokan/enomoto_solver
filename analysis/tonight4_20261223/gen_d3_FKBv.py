"""4T の決め手の計測の作業表 (HEAD5 の依頼、2026-12-24): P58 全 58 問 × 3 腕 × 300 秒、種 6 (FKBv)・種 7 (GU3W)。
腕: d3_def (既定) / d3_w (ENOMOTO_MIP_RR2FIX=0) / d3_n4 (tonight4 の pre の 4 件を全部戻す)。
同じ (問題, 種) の 3 腕は続けて回し、腕の順は問題ごとに 1 つずつずらす。run_dc_t4.py で回す。"""
import json
pre = json.load(open("jobs_t4_s3_FKBv.json"))
P = list(dict.fromkeys(x[0] for x in pre))
n4env = next(x[5] for x in pre if x[4] == "n4t4_pre")
A = [("d3_def", {}), ("d3_w", {"ENOMOTO_MIP_RR2FIX": "0"}), ("d3_n4", n4env)]
for sd in (6, 7):
    J = [[p, "ours", sd, 300, *A[(i + k) % 3]] for k, p in enumerate(P) for i in range(3)]
    json.dump(J, open(f"jobs_d3_s{sd}.json", "w")); print(sd, len(P), len(J))

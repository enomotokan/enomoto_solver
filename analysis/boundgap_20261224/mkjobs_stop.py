"""HEAD5 の依頼 (12-24): 根のカットの止め方を緩める腕と、HiGHS の再スタートを切る腕の作業表 jobs_stop.json。
腕: st_d 既定 / st_b その問題で効いていた上限だけを外す / st_a 時間・ラウンド・停滞を全部外す (根の曲線を最後まで取る)
      hr_d HiGHS 既定 / hr_off HiGHS mip_allow_restart=false (既定で再スタートが起きた問題だけ。起きない問題では道筋が変わらない)
効いていない上限を外しても最初の根の道筋は変わらないので、その腕は回さない。"""
import json
HC = {"ENOMOTO_T_MIP_SUBMIP_HC_CUT_ROUNDS": "25"}  # サブ MIP のラウンドの上限は既定のまま
t = {"ENOMOTO_MIP_CUTCAP_OFF": "t"}
p2t = {"ENOMOTO_T_MIP_CUT_PHASE2_TIME_MULT": "1000"}; p2r = {"ENOMOTO_T_MIP_CUT_PHASE2_ROUNDS": "1000"}
r = {"ENOMOTO_T_MIP_CUT_ROUNDS": "1000", **HC}; s = {"ENOMOTO_T_MIP_CUT_STALL": "1000"}
B = {"thor50dday": t, "nursesched-medium-hint03": t, "netdiversion": t, "uccase9": t, "lotsize": p2t, "50v-10": r, "dano3_5": r, "germanrr": s, "neos-5195221-niemur": s,
     "b1c1s1": p2r, "sp98ar": r, "cmflsp50-24-8-8": t, "gmu-35-50": s, "neos-4300652-rahue": s, "var-smallemery-m6j6": s,
     "brazil3": s}  # brazil3 は解の動きの確かめ (HEAD5、12-24) のために足した。前に「解は動くが下界が伸びない」だった問題
P2 = {"lotsize", "b1c1s1"}  # 第 2 段階へ入る問題は、第 1 段階のラウンドの上限を変えると道筋が変わるので残す
HR = ["50v-10", "dano3_5", "lotsize", "neos-5195221-niemur", "thor50dday"]
J = []
for p, b in B.items():
    a = {**t, **p2t, **p2r, **s, **({} if p in P2 else r)}
    J += [["st_d", p, "ours", 1, 300, {}], ["st_b", p, "ours", 1, 300, b], ["st_a", p, "ours", 1, 300, a]]
    if p in HR: J += [["hr_d", p, "highs", 1, 300, {}], ["hr_off", p, "highs", 1, 300, {"HIGHS_OPT": "mip_allow_restart=false"}]]
json.dump(J, open("jobs_stop.json", "w"), indent=0); print(len(J), "走", len(J) * 5 / 60, "時間")
# 2 台に分ける (同じ問題の腕は全部同じ台)。どちらも、根のカットが主因の問題を先に回す
A = ["thor50dday", "lotsize", "netdiversion", "germanrr", "brazil3", "b1c1s1", "cmflsp50-24-8-8", "neos-4300652-rahue"]
for nm, f in (("a", lambda p: p in A), ("b", lambda p: p not in A)):
    x = [j for j in J if f(j[1])]; x.sort(key=lambda j: (A.index(j[1]) if j[1] in A else list(B).index(j[1])))
    json.dump(x, open(f"jobs_stop_{nm}.json", "w"), indent=0); print(nm, len(x), list(dict.fromkeys(j[1] for j in x)))

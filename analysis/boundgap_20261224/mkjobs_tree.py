"""木が主因の 8 問の入れ替えの作業表 jobs_tree.json (HEAD5 の依頼 12-24)。同じ問題の腕は続けて同じ台で。
tr_d 既定 / tr_bb 下界優先の選び / tr_sb 強分枝の予算を HiGHS と同じに (双対退化でも止めない) / tr_cut 木の分離をいつも (頻度と秒の予算を外す)
tr_h HiGHS 既定 / tr_hoff HiGHS 再スタート切 (既定で再スタートが起きた問題だけ)。
種 2: 差の大きい 4 問で両ソルバーの既定。glass4: 打ち切り値 1.21e9 (最適値 1.2000126e9 より少し上) を両方に渡した形。"""
import json
P = {"glass4": 6, "neos-4954672-berkel": 3, "map10": 0, "traininstance2": 4, "csched008": 2, "reblock115": 2, "sct2": 5, "radiationm18-12-05": 3}
BB = {"ENOMOTO_MIP_DFSBB": "1"}
SB = {"ENOMOTO_MIP_SB_BUDGET_HIGHS": "1", "ENOMOTO_MIP_SB_NO_DEGEN_SKIP": "1"}
CT = {"ENOMOTO_T_MIP_TREE_SEP_RATE": "0", "ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC": "1", "ENOMOTO_T_MIP_TREE_SEP_LP_FRAC": "0"}
J = []
for p, r in P.items():
    J += [["tr_d", p, "ours", 1, 300, {}], ["tr_bb", p, "ours", 1, 300, BB], ["tr_sb", p, "ours", 1, 300, SB], ["tr_cut", p, "ours", 1, 300, CT], ["tr_h", p, "highs", 1, 300, {}]]
    if r: J += [["tr_hoff", p, "highs", 1, 300, {"HIGHS_OPT": "mip_allow_restart=false"}]]
    if p in list(P)[:4]: J += [["tr_d", p, "ours", 2, 300, {}], ["tr_h", p, "highs", 2, 300, {}]]
    if p == "glass4": J += [["tr_co", p, "ours", 1, 300, {"ENOMOTO_MIP_CUTOFF": "1.21e9"}], ["tr_hco", p, "highs", 1, 300, {"HIGHS_OPT": "objective_bound=1.21e9"}]]
json.dump(J, open("jobs_tree.json", "w"), indent=0); print(len(J), "走", len(J) * 5 / 60, "時間")

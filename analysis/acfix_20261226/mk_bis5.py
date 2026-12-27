"""mushroom-best 4T: RMB5 の t (縮退の重み) の確かめ。種ごとに jobs_bis5_s<種>.json (es_uc7 用) と jobs_tip4_s<種>.json (今の先端用) を書く。
種 1〜3 は既定 (bis_def) と t だけ (rmb+t)、種 4・5 はさらに t を外した腕 (rmb-t) と RMB5=0 (bis_RMB5)。"""
import json
def j(s, tag, **e): return ["mushroom-best", "ours", s, 600, tag, {"THREADS": "4", **e}]
for s in range(1, 6):
    a = [j(s, "bis_def_t4"), j(s, "rmb+t_t4", ENOMOTO_MIP_RMB5="t")]
    if s > 3: a += [j(s, "rmb-t_t4", ENOMOTO_MIP_RMB5="wbsgcqe"), j(s, "bis_RMB5_t4", ENOMOTO_MIP_RMB5="0")]
    json.dump(a if s % 2 else a[::-1], open(f"jobs_bis5_s{s}.json", "w"))
    json.dump([j(s, "tip_t4")], open(f"jobs_tip4_s{s}.json", "w"))

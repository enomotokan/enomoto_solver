"""HiGHS の根の終わりのカットの控えを、当方の前処理の後の問題 (fix.mps) の行として足す: python3 hrows.py <接頭辞 (…_t0)> [秒=150]
前処理・再スタートは切 (列の番号を変えないため)。発見的手法は切、打ち切り値 = 最適値。根の終わりの控え (kCallbackMipGetCutPool) を全部足すので、LP に入っていたものより多い。"""
import json, sys, time
import highspy, numpy as np
pre = sys.argv[1]; TL = float(sys.argv[2]) if len(sys.argv) > 2 else 150.0; info = json.load(open(pre + "_info.json")); K = {}
h = highspy.Highs(); h.silent()
for k, v in dict(presolve="off", mip_allow_restart=False, mip_max_nodes=1, mip_heuristic_effort=0.0, threads=1, time_limit=TL, objective_bound=info["cutoff"], mip_rel_gap=0.0).items(): h.setOptionValue(k, v)
h.readModel(pre + "_fix.mps")
def cp(e):
    d = e.data_out; n = d.cutpool_num_cut
    if n: K["c"] = (n, np.array(d.cutpool_lower), np.array(d.cutpool_upper), np.array(d.cutpool_start), np.array(d.cutpool_index), np.array(d.cutpool_value)); K["z"] = d.mip_dual_bound
h.cbMipGetCutPool += cp; t = time.time(); h.run(); t = time.time() - t
g = highspy.Highs(); g.silent(); g.readModel(pre + "_fix.mps"); n = 0
if "c" in K: n, l, u, s, i, v = K["c"]; g.addRows(n, l[:n], u[:n], len(i), s[:n].astype(np.int32), i.astype(np.int32), v)
g.writeModel(pre + "_hrow.mps"); print(json.dumps(dict(pre=pre, ncut=n, hbound=h.getInfo().mip_dual_bound, poolz=K.get("z"), secs=round(t, 1), status=h.modelStatusToString(h.getModelStatus()))))

# HiGHS の根のカットプールを取り出す (cbMipGetCutPool)。使い方: hcut.py mps out.json tl
import sys, json, highspy, numpy as np
mps, out, tl = sys.argv[1], sys.argv[2], float(sys.argv[3])
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
h.setOptionValue("presolve", "off"); h.setOptionValue("time_limit", tl)
h.readModel(mps)
got = []
def cb(e):
    d = e.data_out
    n = d.cutpool_num_cut
    if n == 0: return
    st = np.array(d.cutpool_start[:n+1]); ix = np.array(d.cutpool_index[:st[-1]]); vv = np.array(d.cutpool_value[:st[-1]])
    lo = np.array(d.cutpool_lower[:n]); up = np.array(d.cutpool_upper[:n])
    got.append([( [int(x) for x in ix[st[k]:st[k+1]]], [float(x) for x in vv[st[k]:st[k+1]]], float(lo[k]), float(up[k])) for k in range(n)])
h.cbMipGetCutPool.subscribe(cb)
h.run()
print(len(got), [len(g) for g in got][:10], h.getInfo().mip_dual_bound)
json.dump(got[:3], open(out, "w"))

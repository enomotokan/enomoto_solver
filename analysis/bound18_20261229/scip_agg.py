"""SCIP で「行の同じ係数の列の和」を整数の列 s として足し、優先して分枝する形と、足すだけ・元のままを比べる (上限の見積もり)。
python3 scip_agg.py 問題 腕(base|add|prio) 秒 打ち切り値 種 [最小の列数]"""
import sys, collections, json, time
from mlib import *
from pyscipopt import Model, quicksum
p, arm, tl, cut, seed = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5]); ml = int(sys.argv[6]) if len(sys.argv) > 6 else 10
m = Model(); m.hideOutput(); m.readProblem(p if "/" in p else C + p + ".mps"); V = {v.name: v for v in m.getVars()}; k = 0
if arm != "base":
    a = arrays(load(p)); R = rows_of(a); B = (a["integ"] == 1) & (a["lb"] >= 0) & (a["ub"] <= 1); seen = set()
    for i, (c, v) in enumerate(R):
        if len(c) < ml: continue
        g = collections.defaultdict(list)
        for j, x in zip(c.tolist(), v):
            if B[j]: g[float(x)].append(j)
        for x, J in g.items():
            key = tuple(J)
            if len(J) < ml or key in seen or (len(g) == 1 and a["rl"][i] == a["ru"][i] and len(J) == len(c)): continue
            seen.add(key); ub = int(a["ru"][i] / x + 1e-9) if len(g) == 1 and x > 0 and a["ru"][i] < 1e20 else None
            s = m.addVar(f"agg{k}", vtype="I", lb=0, ub=ub); m.addCons(quicksum(V[a["cn"][j]] for j in J) - s == 0); k += 1
            if arm == "prio": m.chgVarBranchPriority(s, 1000)
    m.setParam("presolving/donotmultaggr", True); m.setParam("presolving/donotaggr", True)
m.setParam("limits/time", tl); m.setParam("limits/memory", 6000); m.setParam("randomization/randomseedshift", seed); m.setObjlimit(cut); t = time.time(); m.optimize()
r = dict(p=p.split("/")[-1], arm=arm, seed=seed, agg=k, st=m.getStatus(), lb=m.getDualbound(), root=m.getDualboundRoot(), nodes=m.getNTotalNodes(), t=round(time.time() - t, 1), obj=m.getObjVal() if m.getNSols() else None, cut=cut)
open("scip_agg.jsonl", "a").write(json.dumps(r) + "\n"); print(json.dumps(r), flush=True)

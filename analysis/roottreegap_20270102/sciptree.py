"""C: 当方の根の終わりの問題 (pool.mps = 前処理の後 + 根のカット + 大域の境界) を SCIP に渡し、木だけを回して、節ごとの下界を記す。
python3 sciptree.py <問題> <書き出しの接頭辞 (…_t0)> <腕> <出力.jsonl> [節=1000] [秒=300] [種=1]
どの腕も: 前処理・再スタート・発見的手法は切、打ち切り値 = 最適値 + 1e-6×max(1,|最適値|)、1T。腕 = + でつなぐ:
  base  SCIP の既定の分枝 (relpscost)・既定の節の選び・カットなし・既定の節の伝播
  fsb   全部の分数の列の完全な強分枝 (vanillafullstrong、反復の上限なし、副作用なし)
  prop  各節で 試し固定 (全部の 0-1 列、空振りで止めない)・被約費用の固定 (連続の列も)・OBBT (全部の列)
  cut   各節でカットのループ (分離は全部 freq 1、回数の上限なし)
  bfs   最良下界の節から
  scut  当方のカットの代わりに (fix.mps から)、SCIP の根のカットを最後まで (根の回数・停滞の上限なし)。木ではカットなし
  hrow  当方のカットの代わりに、HiGHS の根の終わりの行 (<接頭辞>_hrow.mps があれば)"""
import json, os, sys, time
import pyscipopt as sc
p, pre, arm, out = sys.argv[1:5]; NL = int(sys.argv[5]) if len(sys.argv) > 5 else 1000; TL = float(sys.argv[6]) if len(sys.argv) > 6 else 300.0; seed = int(sys.argv[7]) if len(sys.argv) > 7 else 1
F = set(arm.split("+")); info = json.load(open(pre + "_info.json")); CUT = info["cutoff"]
m = sc.Model(); m.hideOutput(); f = pre + ("_hrow.mps" if "hrow" in F else "_fix.mps" if "scut" in F else "_pool.mps"); m.readProblem(f)
m.setPresolve(sc.SCIP_PARAMSETTING.OFF); m.setHeuristics(sc.SCIP_PARAMSETTING.OFF); S = lambda k, v: m.setParam(k, v)
if "cut" in F:
    m.setSeparating(sc.SCIP_PARAMSETTING.AGGRESSIVE)
    for k in m.getParams():
        if k.startswith("separating/") and k.endswith("/freq") and m.getParam(k) >= 0: S(k, 1)
        if k.startswith("separating/") and k.endswith(("/maxrounds", "/maxroundsroot")) and k.count("/") == 2: S(k, -1)
    S("separating/maxrounds", -1); S("separating/maxroundsroot", -1); S("separating/maxstallrounds", 10); S("separating/maxcuts", 1000)
elif "scut" in F:
    m.setSeparating(sc.SCIP_PARAMSETTING.AGGRESSIVE); S("separating/maxrounds", 0); S("separating/maxroundsroot", -1); S("separating/maxstallroundsroot", 30)
else: m.setSeparating(sc.SCIP_PARAMSETTING.OFF)
S("limits/restarts", 0); S("presolving/maxrestarts", 0); S("limits/nodes", NL); S("limits/time", TL); S("timing/clocktype", 2); S("randomization/randomseedshift", seed); S("limits/memory", 6000)
if "fsb" in F: S("branching/vanillafullstrong/priority", 10**6)
if "bfs" in F: S("nodeselection/bfs/stdpriority", 10**6)
if "prop" in F:
    for k, v in {"propagating/probing/freq": 1, "propagating/probing/maxuseless": 0, "propagating/probing/maxtotaluseless": 0, "propagating/probing/maxruns": -1, "propagating/probing/maxfixings": 0, "propagating/redcost/continuous": True, "propagating/redcost/force": True, "propagating/obbt/freq": 1, "propagating/obbt/onlynonconvexvars": False, "propagating/obbt/itlimitfactor": -1.0, "propagating/obbt/tightcontboundsprobing": True}.items(): S(k, v)
off = m.getObjoffset(); m.setObjlimit(CUT); TR = []; t0 = time.time()
class E(sc.Eventhdlr):
    def eventinit(self): self.model.catchEvent(sc.SCIP_EVENTTYPE.NODESOLVED, self)
    def eventexit(self): self.model.dropEvent(sc.SCIP_EVENTTYPE.NODESOLVED, self)
    def eventexec(self, e):
        n = self.model.getNNodes(); z = self.model.getDualbound()
        if not TR or z > TR[-1][1] + 1e-9 * max(1, abs(z)) or n >= TR[-1][0] * 1.2: TR.append([n, z, round(time.time() - t0, 2), self.model.getNLPIterations(), self.model.getNNodesLeft() if hasattr(self.model, "getNNodesLeft") else None])
m.includeEventhdlr(E(), "tr", "節ごとの下界"); m.optimize()
z = m.getDualbound(); TR.append([m.getNNodes(), min(z, CUT), round(time.time() - t0, 2), m.getNLPIterations(), None])
r = dict(problem=p, arm=arm, seed=seed, NL=NL, TL=TL, status=m.getStatus(), cut=CUT, nodes=m.getNNodes(), lb=min(z, CUT), t=round(time.time() - t0, 1), tr=TR)
with open(out, "a") as g: g.write(json.dumps(r) + "\n")
print(p, arm, r["status"], r["nodes"], r["lb"], r["t"])

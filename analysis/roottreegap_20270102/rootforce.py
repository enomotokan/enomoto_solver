"""B: 当方の根の終わりの問題に、SCIP の根で力を 1 つ足す。python3 rootforce.py <問題> <接頭辞 (…_t0)> <腕> <出力.jsonl> [秒=90] [種=1]
pool.mps (当方の根のカット込み) から始め、節 1 で止める。分枝しない。前処理・発見的手法は切 (restart の腕だけ入)。打ち切り値 = 最適値。1T。
腕: none 何も足さない / fix 被約費用 + 試し固定 + OBBT を飽きるまで / sep:<分離の名前> その分離だけを回数の上限なしで / nosb 強分枝をしない (最も分数の列で分枝。none との差が根の強分枝の分) / allsep 全部の分離を aggressive・停滞 30 回まで
   / fix+allsep / restart = fix+allsep に前処理と根の再スタート (固定 0.1% で再スタート、回数の上限なし)。頭に hrow: を付けると HiGHS の根の終わりの行 (…_hrow.mps) から始める。"""
import json, sys, time
import pyscipopt as sc
p, pre, arm, out = sys.argv[1:5]; TL = float(sys.argv[5]) if len(sys.argv) > 5 else 90.0; seed = int(sys.argv[6]) if len(sys.argv) > 6 else 1; info = json.load(open(pre + "_info.json")); CUT = info["cutoff"]
a = arm; f = "_pool.mps"
if a.startswith("hrow:"): a = a[5:]; f = "_hrow.mps"
F = set(a.split("+")); m = sc.Model(); m.hideOutput(); m.readProblem(pre + f); S = m.setParam; OFF, AG = sc.SCIP_PARAMSETTING.OFF, sc.SCIP_PARAMSETTING.AGGRESSIVE; P = m.getParams()
m.setHeuristics(OFF); R = "restart" in F
if not R: m.setPresolve(OFF)
if R: F |= {"fix", "allsep"}
if "allsep" in F:
    m.setSeparating(AG)
    for k in P:
        if k.startswith("separating/") and k.count("/") == 2 and k.endswith("/maxroundsroot"): S(k, -1)
    S("separating/maxroundsroot", -1); S("separating/maxstallroundsroot", 30)
else: m.setSeparating(OFF)
for x in F:
    if x.startswith("sep:"):
        n = x[4:]; S("separating/maxroundsroot", -1); S("separating/maxrounds", -1); S("separating/maxstallroundsroot", 30)
        for s in {"cmir": ["aggregation"], "flowcover": ["aggregation"], "knapsackcover": ["aggregation"], "gomorymi": ["gomory"], "strongcg": ["gomory"]}.get(n, []) + [n]:
            S(f"separating/{s}/freq", 0)
            if f"separating/{s}/maxroundsroot" in P: S(f"separating/{s}/maxroundsroot", -1)
if "fix" in F:
    for k, v in {"propagating/probing/freq": 1, "propagating/probing/maxuseless": 0, "propagating/probing/maxtotaluseless": 0, "propagating/probing/maxruns": -1, "propagating/probing/maxfixings": 0, "propagating/redcost/continuous": True, "propagating/redcost/force": True, "propagating/obbt/freq": 1, "propagating/obbt/onlynonconvexvars": False, "propagating/obbt/itlimitfactor": -1.0, "propagating/obbt/tightcontboundsprobing": True}.items(): S(k, v)
if R: S("presolving/maxrestarts", -1); S("presolving/restartfac", 0.001); S("presolving/immrestartfac", 0.01); S("presolving/subrestartfac", 0.01); S("presolving/restartminred", 0.001)
else: S("presolving/maxrestarts", 0)
(S("branching/mostinf/priority", 10**7) if "nosb" in F else None); S("limits/nodes", 1); S("limits/time", TL); S("timing/clocktype", 2); S("randomization/randomseedshift", seed); S("limits/memory", 3500); m.setObjlimit(CUT); TR = []; t0 = time.time()
class E(sc.Eventhdlr):
    def eventinit(self): self.model.catchEvent(sc.SCIP_EVENTTYPE.LPSOLVED, self)
    def eventexit(self): self.model.dropEvent(sc.SCIP_EVENTTYPE.LPSOLVED, self)
    def eventexec(self, e):
        z = self.model.getDualbound()
        if abs(z) < 1e19 and (not TR or z > TR[-1][1] + 1e-7 * max(1, abs(z))): TR.append([round(time.time() - t0, 2), z, self.model.getNRuns()])
m.includeEventhdlr(E(), "tr", ""); m.optimize(); z = m.getDualbound(); st = m.getStatus()
V = m.getVars(True); nf = sum(1 for v in V if v.getUbGlobal() - v.getLbGlobal() < 1e-9) if st in ("nodelimit", "timelimit") else None
r = dict(problem=p, arm=arm, seed=seed, TL=TL, status=st, cut=CUT, lb=CUT if st in ("infeasible", "optimal") else min(z, CUT), first=TR[0][1] if TR else None, t=round(time.time() - t0, 1), nvars=len(V), nfix=nf, runs=m.getNRuns(), cuts=m.getNCutsApplied() if hasattr(m, "getNCutsApplied") else None, tr=TR[::max(1, len(TR) // 40)] + TR[-1:])
open(out, "a").write(json.dumps(r) + "\n"); print(p, arm, st, r["first"], r["lb"], r["t"], nf)

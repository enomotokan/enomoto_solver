#!/usr/bin/env python3
"""SBLPP 試作の P58 比べ (腕 sbp_def / sbp_on (=1) / sbp_on2 (=2)、4T は名の後ろに _t4 で =2 なし) の集計。
  python3 ana_p58.py res_p58_*.jsonl  → 標準出力に表
- 秒: 最適・実行不能まで解けたらその秒、時間切れ・crash は上限の秒。比は (秒 + 10) の比の相乗平均、問題で引き直す bootstrap の 95% 区間。
- 「経路が同じ」組: 試作が境界を 1 つも置かず刈りもしなかった組 (置いた境界 0・両側が閉じて刈る 0・ノード伝播で刈る 0・Resolve 0)。
  この組は比を 1 と数えた値も出す (README §4 の「1T の比のばらつき」の決まり)。
  そのうち解けた組で既定とノード数が違うものは虫として先に出す。"""
import ast, json, math, random, sys, collections
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        res = r["result"]
        if isinstance(res, str):
            try: res = ast.literal_eval(res)
            except Exception: res = {}
        tl = r.get("tl", 300); st = res.get("status")
        t = min(res.get("time") or tl, tl) if st in ("optimal", "infeasible") else tl
        R[r["problem"]][r["tag"].removesuffix("_t4").removesuffix("_v2")] = dict(t=t, st=st, nodes=res.get("nodes"), obj=res.get("objective"), pp=r.get("sblpp_proto") or {})
ARMS = [(a, n) for a, n in [("sbp_on", "=1"), ("sbp_on2", "=2")] if any(a in v for v in R.values())]
H2 = any(a == "sbp_on2" for a, _ in ARMS)
def idle(pp): return not any(pp.get(k, 0) for k in ("bounds_placed", "pruned_both_closed", "pruned_by_node_prop", "resolves", "fixed_by_closed_side"))
probs = sorted(p for p, v in R.items() if "sbp_def" in v and all(a in v for a, _ in ARMS))
print(f"# SBLPP P58: {len(probs)} 問 (全 3 腕のそろった問題)")
print("| 問題 | def 秒 | =1 秒 | =2 秒 | def ノード | =1 ノード | =2 ノード | =1 置いた境界 / 刈り(両側閉・伝播) / Resolve | =2 置いた境界 (やり直し分) / 刈り / Resolve | 目的値 def / =1 / =2 |")
print("|---|---|---|---|---|---|---|---|---|---|")
bugs = []; objdiff = []
for p in probs:
    v = R[p]; d = v["sbp_def"]
    cells = []
    for a, _ in ARMS:
        pp = v[a]["pp"]
        s = f"{pp.get('bounds_placed',0)} / {pp.get('pruned_both_closed',0)}+{pp.get('pruned_by_node_prop',0)} / {pp.get('resolves',0)}"
        if a == "sbp_on2": s = f"{pp.get('bounds_placed',0)} ({pp.get('redo_placed',0)}) / {pp.get('pruned_both_closed',0)}+{pp.get('pruned_by_node_prop',0)} / {pp.get('resolves',0)}"
        cells.append(s)
        if idle(pp) and d["st"] in ("optimal", "infeasible") and v[a]["st"] == d["st"] and v[a]["nodes"] != d["nodes"]: bugs.append((p, a, d["nodes"], v[a]["nodes"]))
        if d["st"] == "optimal" and v[a]["st"] == "optimal" and d["obj"] is not None and v[a]["obj"] is not None and abs(d["obj"] - v[a]["obj"]) > 1e-6 * max(1, abs(d["obj"])): objdiff.append((p, a, d["obj"], v[a]["obj"]))
    fo = lambda x: "-" if x is None else f"{x:.6g}"
    a2 = "sbp_on2" if H2 else "sbp_on"
    print(f"| {p} | {d['t']:.1f} | {v['sbp_on']['t']:.1f} | {v[a2]['t']:.1f} | {d['nodes']} | {v['sbp_on']['nodes']} | {v[a2]['nodes']} | {cells[0]} | {cells[-1]} | {fo(d['obj'])} / {fo(v['sbp_on']['obj'])} / {fo(v[a2]['obj'])} |")
print()
print("虫の疑い (試作が何もしないのに解けた組のノード数が既定と違う):", bugs if bugs else "なし")
print("最適値の食い違い (両方最適で目的値が違う):", objdiff if objdiff else "なし")
random.seed(1)
def ratio(pairs):
    ps = list(pairs); ls = [math.log(pairs[q]) for q in ps]; bs = []
    for _ in range(2000):
        smp = random.choices(ls, k=len(ls)); bs.append(math.exp(sum(smp) / len(smp)))
    bs.sort(); return math.exp(sum(ls) / len(ls)), bs[50], bs[1949]
def show(name, pairs):
    m, lo, hi = ratio(pairs); print(f"{name}: {m:.3f} [{lo:.3f}, {hi:.3f}] ({len(pairs)} 問)")
print()
for a, nm in ARMS + ([("sbp_on2", "=2/=1")] if H2 else []):
    base = "sbp_on" if nm == "=2/=1" else "sbp_def"
    pr = {p: (R[p][a]["t"] + 10) / (R[p][base]["t"] + 10) for p in probs}
    show(f"{nm if nm == '=2/=1' else nm + '/def'}", pr)
    if nm != "=2/=1":
        same = {p for p in probs if idle(R[p][a]["pp"])}
        show(f"{nm}/def (経路が同じ {len(same)} 組を 1)", {p: (1.0 if p in same else x) for p, x in pr.items()})
        act = {p: x for p, x in pr.items() if p not in same}
        if act: show(f"{nm}/def (試作が働いた組だけ)", act)
        solved = lambda a2: sum(1 for p in probs if R[p][a2]["st"] in ("optimal", "infeasible"))
        print(f"  解けた数 def {solved('sbp_def')} / {nm} {solved(a)}")
print()
tot = collections.Counter()
for p in probs:
    for a, nm in ARMS:
        for k, x in R[p][a]["pp"].items(): tot[(nm, k)] += x
for _, nm in ARMS:
    print(nm, {k: tot[(nm, k)] for (n, k) in tot if n == nm})
# 手間 (時計を入れた版から): 試作の分 (被約費用の計算・rp_side・ノード伝播) の全体の秒に対する割合
for a, nm in ARMS:
    tt = sum(R[p][a]["t"] for p in probs); ns = {k: sum(R[p][a]["pp"].get(k, 0) for p in probs) / 1e9 for k in ("ns_child_lp", "ns_rc", "ns_rp_side", "ns_node_prop")}
    if any(ns.values()): print(f"{nm} 手間 (全体 {tt:.0f} 秒に対し %):", {k: round(100 * x / tt, 3) for k, x in ns.items()})

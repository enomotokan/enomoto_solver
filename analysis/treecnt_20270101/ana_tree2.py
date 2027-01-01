"""種 2・3 と点数の集計。python3 ana_tree2.py <seeds|why>。手間 = Σ (節の反復 × 行の重さ)、deep の記録から節ごとに正確に積む"""
import json, math, sys, statistics as st, collections
from probs import GROUP
def need(c, t): return next((i for i, v in enumerate(c) if v >= t - 1e-9), None)
def eff(r): # 節ごとの手間の累計
    s = 0; o = []
    for v in r["deep"]: s += (v[3] + v[4]) * (v[5] if len(v) > 5 else 1.0); o.append(s)
    return o
def cmp(a, b): # b の a に対する (節の比, 手間の比)。低い方の下界まで
    if not a["curve"] or not b["curve"]: return None
    t = min(a["curve"][-1], b["curve"][-1])
    if t < 1e-4: return None
    i, j = need(a["curve"], t), need(b["curve"], t); x = ((j + 1) / (i + 1), None if "deep" not in a or "deep" not in b else eff(b)[j] / max(1, eff(a)[i])); return x
g = lambda v: math.exp(st.mean(map(math.log, v)))
if sys.argv[1] == "seeds":
    R = collections.defaultdict(dict)
    for f in ("gub_tree.jsonl", "gub_tree_seeds.jsonl"):
        for r in map(json.loads, open(f)):
            if r.get("curve"): R[r["problem"], r["seed"]][r["arm"]] = r
    N = {}; print("| 問題 | 群 | 節の比 R/列 (種 1・2・3) | 節の比 全種類/列 | 手間の比 R/列 (種 2・3) | 手間の比 全種類/列 | 閉じた % 列 | R | 全種類 |\n|---|---|---|---|---|---|---|---|---|")
    for p in dict.fromkeys(k[0] for k in R if k[1] > 1):
        q = {x: [cmp(R[p, s]["C"], R[p, s][x]) if {"C", x} <= set(R.get((p, s), {})) else None for s in (1, 2, 3)] for x in ("CR", "MIX")}; N[p] = q; f = lambda v, k: "・".join("—" if e is None or e[k] is None else f"{e[k]:.2f}" for e in v)
        print(f"| {p} | {GROUP[p]} | {f(q['CR'], 0)} | {f(q['MIX'], 0)} | {f(q['CR'][1:], 1)} | {f(q['MIX'][1:], 1)} | " + " | ".join("・".join(f"{100 * R[p, s][x]['curve'][-1]:.1f}" if R[p, s].get(x, {}).get("curve") else "—" for s in (1, 2, 3)) for x in ("C", "CR", "MIX")) + " |")
    for x in ("CR", "MIX"):
        for k, nm in ((0, "節"), (1, "手間")):
            v = {p: [e[k] for e in q[x] if e and e[k]] for p, q in N.items()}; v = {p: w for p, w in v.items() if len(w) == 3 - k}; a = [p for p, w in v.items() if max(w) <= 0.8]; b = [p for p, w in v.items() if min(w) >= 1.25]
            print(f"\n{x} {nm}: 全部の種で 2 割以上減 {len(a)} (対照でない {sum(GROUP[p] != '対照' for p in a)}) {a}\n   全部の種で 25% 以上増 {len(b)} {b}\n   幾何平均 {g([g(w) for w in v.values()]):.3f} ({len(v)} 問)")
else:
    R = collections.defaultdict(dict)
    for r in map(json.loads, open("gub_tree_why.jsonl")):
        if r.get("curve"): R[r["problem"], r["seed"]][r["arm"]] = r
    C = {(r["problem"], r["seed"]): r for f in ("gub_tree.jsonl", "gub_tree_seeds.jsonl") for r in map(json.loads, open(f)) if r.get("arm") == "C" and r.get("curve")}
    A = [a for a in dict.fromkeys(a for v in R.values() for a in v) if a != "MIX"]; print("積 (MIX) を 1 とした、同じ下界までの手間の比 (種 1・2)。列の欄だけは節の比\n| 問題 | 1 列 (節) | " + " | ".join(A) + " |\n|---" + "|---" * (len(A) + 1) + "|"); G = collections.defaultdict(dict)
    for p in dict.fromkeys(k[0] for k in R):
        row = []
        for a in ["C"] + A:
            w = [cmp(R[p, s]["MIX"], C.get((p, s)) if a == "C" else R[p, s][a]) for s in (1, 2) if "MIX" in R.get((p, s), {}) and (C.get((p, s)) if a == "C" else a in R[p, s])]; w = [e[a != "C"] for e in w if e]; row.append("・".join(f"{x:.2f}" for x in w) or "—")
            if w and a != "C": G[a][p] = g(w)
        print(f"| {p} | " + " | ".join(row) + " |")
    for a, d in G.items(): print(a, "幾何平均", round(g(d.values()), 3), "問題", len(d), "1 割以上 減", sum(v <= 0.9 for v in d.values()), "増", sum(v >= 1.1 for v in d.values()))

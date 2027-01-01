"""E の小さな木の集計 (README 1.21 節): python3 ana_ectree.py → ectree.txt。節の比・手間の比は同じ下界まで。手間 = 反復 × 行の重さ。"""
import json, sys
import numpy as np
from common import D
from probs import GROUP
_a = sys.argv; exec(open(D / "ana_tree2.py").read().split("if sys.argv[1]")[0])
R = {}
for r in map(json.loads, open(D / "gub_tree_ecut.jsonl")):
    if r.get("curve"): R[r["problem"], r["seed"], r["arm"]] = r
P = list(dict.fromkeys(k[0] for k in R)); S = sorted({k[1] for k in R}); ok = lambda q: [e for e in q if e and e[1]]
def raw(r): # 行の重さを掛けない反復の累計にした写し
    return dict(r, deep=[v[:5] + [1.0] for v in r["deep"]])
CMP = [("C:oc", "C:oc:e"), ("MIX:o", "MIX:o:e"), ("MIX:o", "MIX:o:e3"), ("MIX:oc", "MIX:o"), ("C:oc", "MIX:oc"), ("C:oc", "MIX:o")]
print("| 問題 | 群 | " + " | ".join(f"{b} ÷ {a}: 節・手間 (種 {'・'.join(map(str, S))})" for a, b in CMP) + " |\n|---|---|" + "---|" * len(CMP)); Q = {c: {} for c in CMP}; U = {c: {} for c in CMP}
for p in P:
    row = []
    for a, b in CMP:
        q = [cmp(R[p, s, a], R[p, s, b]) if (p, s, a) in R and (p, s, b) in R else None for s in S]; Q[a, b][p] = q; U[a, b][p] = [cmp(raw(R[p, s, a]), raw(R[p, s, b])) if q[i] else None for i, s in enumerate(S)]; row.append(" / ".join(f"{e[0]:.2f}・{e[1]:.2f}" if e and e[1] else "—" for e in q))
    print(f"| {p} | {GROUP[p]} | " + " | ".join(row) + " |")
for c in CMP:
    v = {p: q for p, q in Q[c].items() if len(ok(q)) == len(S)}; print(f"\n{c[1]} ÷ {c[0]} ({len(v)} 問)")
    for k, nm in ((0, "節"), (1, "手間")): a = [p for p, q in v.items() if max(e[k] for e in q) <= .8]; b = [p for p, q in v.items() if min(e[k] for e in q) >= 1.25]; print(f"  {nm}: 全部の種で 2 割以上減 {len(a)} (対照でない {sum(GROUP[p] != '対照' for p in a)}) {a}\n      25% 以上増 {len(b)} {b}\n      幾何平均 {g([g([e[k] for e in q]) for q in v.values()]):.2f}")
    print(f"  行の重さを掛けない反復の比の幾何平均 {g([g([e[1] for e in ok(U[c][p])]) for p in v]):.2f}")
print("\n| 問題 | 腕ごとの 片側の不等式/節・残したカット/節・最後の 20 節の行の重さ (種の平均) |\n|---|---|")
for p in P: print(f"| {p} | " + "、".join(f"{a} {np.mean([w[0] for w in z]):.1f}・{np.mean([w[1] for w in z]):.1f}・{np.mean([w[2] for w in z]):.2f}" for a in ("C:oc", "C:oc:e", "MIX:oc", "MIX:o", "MIX:o:e", "MIX:o:e3") if (z := [(np.mean([v[2] for v in t]), np.mean([v[3] for v in t]), np.mean([v[6] for v in t[-20:]])) for s in S if (p, s, a) in R and (t := R[p, s, a].get("st2"))])) + " |")
print("\n終わり方 (解けた / 節の上限 / 時間): " + "、".join(f"{a} " + "/".join(str(sum(r["why"] == w for k, r in R.items() if k[2] == a)) for w in ("解けた", "節の上限", "時間")) for a in ("C:oc", "C:oc:e", "MIX:oc", "MIX:o", "MIX:o:e", "MIX:o:e3")))

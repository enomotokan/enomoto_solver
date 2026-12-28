"""run.py の結果をまとめる: python3 tab.py <結果.jsonl>…  状態の数・版どうしの違い・HiGHS との違い・守りの解き直し・破れの大きい点"""
import json, sys, statistics as st
from collections import Counter, defaultdict
R = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
G = defaultdict(dict)
for r in R: G[(r["set"], r["p"])][(r["arm"], r["th"], r["solver"])] = r
low = lambda s: {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded", "Time limit reached": "time_limit", "Primal infeasible or unbounded": "infeasible_or_unbounded"}.get(s, s)
rel = lambda a, b: abs(a - b) / max(1, abs(a), abs(b))
arms = sorted({k for g in G.values() for k in g if k[0] != "highs"}, key=lambda k: (k[1], k[2], ["r037", "r037g", "r037h", "tip"].index(k[0])))
print(f"行 {len(R)} 問題 {len(G)}")
print("\n== 状態の数")
for s in dict.fromkeys(k[0] for k in G):
    for a in arms + [("highs", 1, "-")]:
        c = Counter(low(g[a]["status"]) for k, g in G.items() if k[0] == s and a in g)
        if c: print(f"  {s:7} {a[0]:6} {a[1]}T {a[2]:8} {dict(c)}")
def brief(r):
    c = r.get("chk") or {}; g = c.get("guard") or {}
    return f"{low(r['status'])}/{r.get('obj')}/{r.get('t')}s" + (f" 守り {g['g']:.1e} (破れ {g['viol']:.1e} 係数 {g['big']:.1e} |右辺| {g['rhs']:.1e} Σ|ax| {g['sabs']:.1e})" if g else "") + (f" bnd {c['bnd_rel']:.1e}" if c else "") + (f" rc{r['rc']} {r['err'][-150:]!r}" if r["status"] == "crash" else "")
for th, so in dict.fromkeys(a[1:] for a in arms):
    print(f"\n== {th}T {so}: 版で状態か目的値 (相対 1e-6) が違う")
    same = 0; T = defaultdict(list)
    for k, g in G.items():
        v = {a[0]: g[a] for a in arms if a[1:] == (th, so) and a in g}
        if len(v) < 2: continue
        x = list(v.values()); same += len({r.get("xh") for r in x}) == 1 and len({r["status"] for r in x}) == 1
        if all(low(r["status"]) == "optimal" for r in x):
            for a in ("r037g", "tip"):
                if a in v and "r037" in v: T[a].append((v[a]["t"], v["r037"]["t"], k[1]))
        if len({low(r["status"]) for r in x}) > 1 or (x[0].get("obj") is not None and max(rel(x[0]["obj"], r["obj"]) for r in x) > 1e-6):
            print("  ", *k); [print("      ", a, brief(r)) for a, r in v.items()]
            if ("highs", 1, "-") in g: print("       highs", brief(g[("highs", 1, "-")]))
    print("  状態と点がビット一致:", same)
    import math
    for a, L in T.items(): print(f"  秒の比 {a}/r037 (両方最適 {len(L)} 問、1 秒足し): {math.exp(st.mean(math.log((x+1)/(y+1)) for x,y,_ in L)):.4f}")
print("\n== HiGHS と違う (両方が結論を出し、状態か目的値 1e-6 が違う)・破れ 1e-6 超えの最適")
for k, g in G.items():
    h = g.get(("highs", 1, "-"))
    for a in arms:
        if a not in g: continue
        r = g[a]; s = low(r["status"]); bad = []
        if h and low(h["status"]) in ("optimal", "infeasible", "unbounded") and s in ("optimal", "infeasible", "unbounded"):
            if s != low(h["status"]): bad.append("状態")
            elif s == "optimal" and rel(r["obj"], h["obj"]) > 1e-6: bad.append(f"目的値 {rel(r['obj'], h['obj']):.1e}")
        c = r.get("chk")
        if c and s == "optimal":
            if c["bnd_rel"] > 1e-6: bad.append("境界の破れ")
            if c["guard"] and c["guard"]["g"] > 1e-6: bad.append("行の破れ")
            if rel(c["obj"], r["obj"]) > 1e-9: bad.append("目的値の計算")
        if s in ("crash", "killed", "not_solved"): bad.append(s)
        if bad: print("  ", *k, *a, bad, brief(r), "| highs", h and brief(h))
print("\n== 守りの解き直しが走った")
for k, g in G.items():
    for a in arms:
        if a in g and g[a].get("lpcheck"): print("  ", *k, *a, brief(g[a]), g[a]["lpcheck"])

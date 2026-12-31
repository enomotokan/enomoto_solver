"""runs.jsonl の集計: vdtab.py [runs.jsonl]"""
import json, math, random, sys
from collections import Counter
from pathlib import Path
F = sys.argv[1] if len(sys.argv) > 1 else "/home/user/vd/runs.jsonl"; S = json.load(open(Path("/home/user/enomoto_solver/analysis") / "rel240g_20261228/solu.json"))
R = {(r["set"], r["th"], r["problem"], r["ver"]): r for r in map(json.loads, open(F))}; OK = ("optimal", "infeasible", "unbounded"); ok = lambda r: r["status"] in OK  # noqa: E731
def boot(v):
    rnd = random.Random(0); B = sorted(math.exp(sum(rnd.choices(v, k=len(v))) / len(v)) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (math.exp(sum(v) / len(v)), B[100], B[3899])
sec = lambda r: min(r["time"], r["tl"]) if ok(r) else r["tl"]  # noqa: E731
gap = lambda p, o: None if o is None or S.get(p, {}).get("kind") != "opt" else abs(o - S[p]["value"]) / max(1.0, abs(S[p]["value"]))  # noqa: E731
L = {}
for s, th in (("x1", 4), ("q1", 4), ("x1", 1), ("q1", 1), ("r30", 4), ("r30", 1)):
    P = [p for (a, b, p, v) in R if (a, b, v) == (s, th, "old") and (a, b, p, "new") in R]
    if not P: continue
    A = {p: (R[s, th, p, "old"], R[s, th, p, "new"]) for p in P}; L[s, th] = {p: math.log((sec(n) + 10) / (sec(o) + 10)) for p, (o, n) in A.items()}
    print(f"\n== {s} {th}T {len(P)} 問: 比 {boot(list(L[s, th].values()))} 解けた数 {sum(ok(o) for o, n in A.values())} → {sum(ok(n) for o, n in A.values())}  終わり方 元 {dict(Counter(o['status'] for o, n in A.values()))} 今 {dict(Counter(n['status'] for o, n in A.values()))}")
    B = [L[s, th][p] for p, (o, n) in A.items() if ok(o) and ok(n)]
    if B: print(f"  両方が解けた {len(B)} 問: {boot(B)}")
    for p, x in sorted(L[s, th].items(), key=lambda t: t[1]):
        o, n = A[p]
        if abs(x) >= math.log(1.3) or ok(o) != ok(n): print(f"  {'速' if x < 0 else '遅'} {p}: {o['time']:.1f} ({o['status']}) → {n['time']:.1f} ({n['status']})  比 {math.exp(x):.2f}")
    for p, (o, n) in A.items():
        if not (ok(o) and ok(n)): print(f"  解けない {p}: 解 {o.get('obj')} → {n.get('obj')} (最適との差 {gap(p, o.get('obj'))} → {gap(p, n.get('obj'))})  下界 {o.get('bound')} → {n.get('bound')} (差 {gap(p, o.get('bound'))} → {gap(p, n.get('bound'))})")
for th in (4, 1):
    if ("x1", th) in L and ("q1", th) in L: a, b = L["x1", th], L["q1", th]; print(f"\nP58 {th}T 2 つの並びの平均:", boot([(a[p] + b[p]) / 2 for p in a if p in b]))
print("\n== 答えの食い違い")
for (s, th, p, v), r in R.items():
    k = S.get(p); o, b = r.get("obj"), r.get("bound"); m = []
    if r["status"] in ("crash", "killed"): m.append(str(r.get("err", ""))[-150:])
    if k and k["kind"] == "opt":
        z = k["value"]; e = 1e-6 * max(1, abs(z))
        if r["status"] in ("infeasible", "unbounded"): m.append("最適値があるのに " + r["status"])
        if b is not None and b > z + e: m.append(f"下界 {b} > 最適値 {z}")
        if o is not None and o < z - e: m.append(f"解 {o} < 最適値 {z}")
        if r["status"] == "optimal" and o is not None and o - z > 1.05e-4 * max(1, abs(z)): m.append(f"最適と答えた解 {o} が最適値 {z} より悪い")
    if k and k["kind"] == "inf" and o is not None: m.append(f"解なしの問題に解 {o}")
    q = [x for (_, _, pp, _), x in R.items() if pp == p and x["status"] == "optimal"]
    if r["status"] == "optimal" and max(x["obj"] for x in q) - r["obj"] > 2.1e-4 * max(1, abs(r["obj"])): m.append(f"走どうしで最適値が違う {r['obj']}")
    if m: print(" ", s, f"{th}T", p, v, r["status"], "; ".join(m))

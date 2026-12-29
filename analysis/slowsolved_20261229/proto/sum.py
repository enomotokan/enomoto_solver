"""python sum.py <腕> <並び,..> [th,..]: def (4 つ目の引数で替えられる) との比 ((秒+10) の比の問題ごとの幾何平均)"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P58 = set(json.loads((D.parents[1] / "lcggain_20261208/p58.json").read_text())); R = {(r["p"], r["q"], r["th"], r["arm"]): r for r in map(json.loads, open(D / "res.jsonl"))}
arm, QS = sys.argv[1], sys.argv[2].split(","); B = sys.argv[4] if len(sys.argv) > 4 else "def"; t = lambda r: min(r["time"], r["tl"]) if r["status"] == "optimal" else r["tl"]; g = lambda v: math.exp(sum(v) / len(v))
for th in map(int, (sys.argv[3] if len(sys.argv) > 3 else "1,4").split(",")):
    for nm, f in (("P58", lambda p: p in P58), ("足した問題", lambda p: p not in P58)):
        K = [(p, q) for (p, q, h, a) in R if h == th and a == arm and q in QS and f(p) and (p, q, th, B) in R]
        if not K: continue
        L = {k: math.log((t(R[*k, th, arm]) + 10) / (t(R[*k, th, B]) + 10)) for k in K}; M = {}
        for (p, _), v in L.items(): M.setdefault(p, []).append(v)
        n = lambda a: sum(R[*k, th, a]["status"] == "optimal" for k in K)
        print(f"{th}T {nm}: {len(K)} 組 比 {g([sum(v) / len(v) for v in M.values()]):.3f} 解けた {n(B)} → {n(arm)}、並びごと " + " ".join(f"{q} {g([v for k, v in L.items() if k[1] == q]):.3f}" for q in QS if any(k[1] == q for k in L)))
        for k, v in sorted(L.items(), key=lambda e: e[1]):
            if abs(v) > .15: a, b = R[*k, th, B], R[*k, th, arm]; print(f"    {k[0]} {k[1]}: {t(a):.1f} → {t(b):.1f} ({a['status']} → {b['status']}, ノード {a.get('nodes')} → {b.get('nodes')})")
        for k in K:
            a, b = R[*k, th, B], R[*k, th, arm]
            if a["status"] == b["status"] == "optimal" and abs(a["obj"] - b["obj"]) > 2e-4 * max(1, abs(a["obj"])): print("目的値の食い違い", k, a["obj"], b["obj"])
            if "crash" in (a["status"], b["status"]): print("異常", k, a["status"], b["status"])

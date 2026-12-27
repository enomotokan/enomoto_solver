"""README 3 節の決めどおりの集計: python3 ana.py"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent; R = {(r["p"], r["arm"], r["v"]): r for r in map(json.loads, open(D / "res.jsonl"))}; ALL = json.load(open(D / "problems.json"))
ARMS = [("en", v) for v in ("x1", "q3", "q4", "q5", "q6")] + [("s", v) for v in ("x1", "q4", "q5")] + [("hg", v) for v in ("x1", "q4", "q5", "q6")]
P = [p for p in ALL if all((p, *a) in R for a in ARMS)]; mean = lambda v: sum(v) / len(v); ok = lambda r: r["status"] == "optimal" and r["time"] <= 60
S = lambda p, a, v: math.log((R[p, a, v]["time"] if ok(R[p, a, v]) else 60) + 10); N = lambda p, a, v: math.log((R[p, a, v]["nodes"] or 0) + 10)
def ci(x):
    g = random.Random(1); n = len(x); b = sorted(sum(g.choices(x, k=n)) / n for _ in range(10000)); return "%.3f [%.3f, %.3f]" % tuple(math.exp(t) for t in (mean(x), b[250], b[9749]))
Q = ("q4", "q5", "q6"); d = lambda Y, a, p, base="x1", q=Q: mean([Y(p, a, v) for v in q]) - Y(p, a, base)
print(f"{len(P)} / {len(ALL)} 問\n\n| 比 | 秒+10 | 節点+10 |\n|---|---|---|")
row = lambda t, f: print(f"| {t} | {ci([f(S, p) for p in P])} | {ci([f(N, p) for p in P])} |")
row("**D: ENOMOTO q4〜q6 の平均 ÷ ×1**", lambda Y, p: d(Y, "en", p)); row("**B: ENOMOTO q4〜q6 の平均 ÷ q3 (選ぶのに使った並び、偏りだけ)**", lambda Y, p: d(Y, "en", p, "q3")); row("ENOMOTO ×1 ÷ q3", lambda Y, p: Y(p, "en", "x1") - Y(p, "en", "q3"))
row("HiGHS q4〜q6 の平均 ÷ ×1", lambda Y, p: d(Y, "hg", p)); row("差 (ENOMOTO の D ÷ HiGHS の D)", lambda Y, p: d(Y, "en", p) - d(Y, "hg", p))
for v in Q: row(f"ENOMOTO {v} ÷ ×1", lambda Y, p: Y(p, "en", v) - Y(p, "en", "x1"))
W3 = ("x1", "q4", "q5"); row("**REORDER=s ÷ 既定 (×1・q4・q5 の平均)**", lambda Y, p: mean([Y(p, "s", v) - Y(p, "en", v) for v in W3]))
for v in W3: row(f"REORDER=s ÷ 既定: {v}", lambda Y, p: Y(p, "s", v) - Y(p, "en", v))
row("REORDER=s の q4・q5 の平均 ÷ ×1", lambda Y, p: d(Y, "s", p, q=("q4", "q5")))
for v in ("x1",) + Q: row(f"ENOMOTO ÷ HiGHS: {v}", lambda Y, p: Y(p, "en", v) - Y(p, "hg", v))
print("\n解けた数:", "、".join(f"{a} {v} {sum(ok(R[p, a, v]) for p in P)}" for a, v in ARMS))
print("×1 が q4〜q6 のうち何番目に速いか (1 が最速、同じ並びなら 4 通りが同数):", {k: sum(1 + sum(S(p, "en", v) < S(p, "en", "x1") for v in Q) == k for p in P) for k in (1, 2, 3, 4)})
bad = []
for p in P:
    o = [R[p, *a]["obj"] for a in ARMS if ok(R[p, *a])]
    if o and max(o) - min(o) > 1e-6 * max(1, abs(o[0])): bad.append((p, min(o), max(o)))
    if (e := [(a, R[p, *a]["status"]) for a in ARMS if R[p, *a]["status"] not in ("optimal", "time_limit")]): bad.append((p, e))
print("目的値・状態の食い違い:", bad or "なし"); f = lambda r: (f"{r['time']:.1f}" if ok(r) else "TL") + f"/{r['nodes']}"
print("\n| 問題 | " + " | ".join(f"{a} {v}" for a, v in ARMS) + " | D |\n|" + "---|" * (len(ARMS) + 2))
for p in sorted(P, key=lambda p: -d(S, "en", p)): print(f"| {p} | " + " | ".join(f(R[p, *a]) for a in ARMS) + f" | {math.exp(d(S, 'en', p)):.2f} |")

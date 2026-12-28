"""P58 4T の ×1・q1・q2 の平均と、種を足した 2 問: python3 cmp3.py"""
import json, math
R = {}
for f in ("res_p58_4t.jsonl", "res_p58q_4t.jsonl"):
    for l in open(f):
        r = json.loads(l); R.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r["result"]
T = lambda r: min(r.get("time") or 60, 60) if r["status"] == "optimal" else 60.0
base = lambda p: p[:-3] if p[-3:] in ("_q1", "_q2") else p
def stat(L):
    n = len(L); m = sum(L) / n; sd = (sum((x - m) ** 2 for x in L) / max(n - 1, 1)) ** .5
    return f"{math.exp(m):.3f} [{math.exp(m-1.96*sd/n**.5):.3f}, {math.exp(m+1.96*sd/n**.5):.3f}] n={n}"
for pad in (1.0, 10.0):
    G = {}; by = {}
    for (p, s), d in R.items():
        if len(d) < 2 or s != 1: continue
        g = p[-2:] if p != base(p) else "x1"; v = math.log((T(d["fix"]) + pad) / (T(d["old"]) + pad))
        G.setdefault(g, []).append(v); by.setdefault(base(p), []).append(v)
    print(f"+{pad:.0f} 秒:", "; ".join(f"{g} {stat(L)}" for g, L in sorted(G.items())), "; 3 通りの平均 (問題ごと)", stat([sum(v) / len(v) for v in by.values()]))
    if pad == 1.0: keep = by
print("状態の変化・目的値の食い違い")
for k, d in sorted(R.items()):
    if len(d) < 2: continue
    a, b = d["old"], d["fix"]
    if a["status"] != b["status"]: print(" ", k, a["status"], round(T(a), 1), "->", b["status"], round(T(b), 1))
    if a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-4 * max(1, abs(a["objective"])) * 1.5: print("  !!", k, a["objective"], b["objective"])
print("問題ごと (3 通りの平均の比が 1.1 以上・0.9 以下)")
for p, v in sorted(keep.items(), key=lambda t: -sum(t[1])):
    m = math.exp(sum(v) / len(v))
    if m >= 1.1 or m <= .9: print(f"  {p:20s} {m:.2f}", " ".join(f"{T(R[(p+q,1)]['old']):.1f}->{T(R[(p+q,1)]['fix']):.1f}" for q in ("", "_q1", "_q2")))
print("種 1〜4 (×1)")
for p in ("physiciansched6-2", "swath1"):
    print(" ", p, " ".join(f"{T(R[(p,s)]['old']):.1f}->{T(R[(p,s)]['fix']):.1f}" for s in (1, 2, 3, 4)), "比", stat([math.log((T(R[(p, s)]['fix']) + 1) / (T(R[(p, s)]['old']) + 1)) for s in (1, 2, 3, 4)]))

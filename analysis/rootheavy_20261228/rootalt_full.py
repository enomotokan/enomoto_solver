"""rootalt.py の @full の記録で def と qt を比べる: python3 rootalt_full.py <出力.jsonl>
秒+10 の比は、どちらも解けない組を外したものと含めたもの (300 秒と置く) の両方。解・下界は相対 1e-6 より大きい差だけを良い・悪いと数え、向きは暫定解と下界の並びから決める (元の問題の向き)"""
import json, math, random, sys
D = {}
for r in map(json.loads, open(sys.argv[1])): D.setdefault(r["p"], {})[r["arm"].split("@")[0]] = r
f = lambda v: None if v == "None" or "inf" in v else float(v)
OK = ("optimal", "infeasible"); T = []; sol = {}; bnd = {}; n = [0, 0]
def cmp(a, b, up):  # b が a より良いか (up = 大きい方が良い)
    if a is None and b is None: return 0
    if a is None or b is None: return 1 if a is None else -1
    return 0 if abs(a - b) <= 1e-6 * max(1, abs(a)) else (1 if (b > a) == up else -1)
for p, d in sorted(D.items()):
    if len(d) < 2: print("片方だけ", p); continue
    a, b = d["def"]["res"], d["qt"]["res"]; oa, ob = a[0] in OK, b[0] in OK; n[0] += oa; n[1] += ob
    x, y = a[1] if oa else 300, b[1] if ob else 300; T.append((x, y, oa or ob)); o = ""
    if not (oa and ob):
        pr = [(f(r[2]), f(r[3])) for r in (a, b) if f(r[2]) is not None and f(r[3]) is not None]; mn = all(q >= w - 1e-6 * max(1, abs(q)) for q, w in pr)
        s, w = cmp(f(a[2]), f(b[2]), not mn), cmp(f(a[3]), f(b[3]), mn) if not (oa or ob) else (1 if ob else -1); sol[s] = sol.get(s, 0) + 1; bnd[w] = bnd.get(w, 0) + 1; o = f"解 {s:+d} 下界 {w:+d}"
    print(p, "根", d["def"].get("sec"), d["qt"].get("sec"), "|", *a, "|", *b, "|", o)
def g(M): return math.exp(sum(math.log((y + 10) / (x + 10)) for x, y, _ in M) / len(M))
for nm, M in (("どちらかが解けた", [t for t in T if t[2]]), ("全部", T)):
    random.seed(1); B = sorted(g(random.choices(M, k=len(M))) for _ in range(4000)); print(f"{nm} {len(M)} 問 秒+10 の比 {g(M):.3f} ({B[100]:.3f}〜{B[3899]:.3f}) 秒の和 {sum(m[0] for m in M):.0f} → {sum(m[1] for m in M):.0f}")
print("解けた", n, "解 (良 +1・同 0・悪 -1)", sol, "下界", bnd)

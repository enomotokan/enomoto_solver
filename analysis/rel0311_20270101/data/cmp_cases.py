"""cases.py の出力を並べる。python3 cmp_cases.py 名=出力 …  どれかで誤る例だけを出す"""
import json, sys
L = {}; K = []
for a in sys.argv[1:]:
    k, f = a.split("="); K.append(k)
    for r in map(json.loads, open(f)): L.setdefault(r["p"], {"w": r["want"]}).setdefault(k, []).append(r["r"])
bad = lambda r, w: r[0] != "optimal" or r[3] > 1e-6 or (w is not None and abs(r[1] - w) > 2e-6 * max(1, abs(w)))
n = 0
for p, d in sorted(L.items()):
    a = [r[1] for k in K for r in d.get(k, []) if r[1] is not None]
    if any(bad(r, d["w"]) for k in K for r in d.get(k, [])) or a and max(a) - min(a) > 1e-5 * max(1, abs(a[0])):
        n += 1; print(p, "正", d["w"], " | ".join(f"{k}: " + ",".join(f"{'×' if bad(r, d['w']) else ''}{r[0][:10]} {r[1]} {r[2]}s {r[3]:.0e}" for r in d.get(k, [])) for k in K))
print("例", len(L), "違い・誤り", n)

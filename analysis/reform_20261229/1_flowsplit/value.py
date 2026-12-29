"""「まとめた 1 本を下界の値だけに使い、LP には残さない」腕の得の上限を、既定の走 (sec_sel_1t.jsonl) から見積もる (解き直しはしない)。
V = ループの前の書き換えの下界と、そこまでの秒 (es14、1T、種 1 のログ)。ほかの 6 問は秒 0・効き目なしと置く (この腕に有利な側)。
木は既定と同じ道をたどるとし、秒は 既定 + 前の秒。下界が最適値に届く p200x1188c だけは、最適解がすぐ見つかる B の実測 0.6 秒とする (これも有利な側)。"""
import json, math, os
V = {"beasleyC3": (739.538, 2.94), "exp-1-500-5-5": (65793.55, 1.55), "lotsize": (1446016.7, 37.07), "mc11": (8607.04, .74), "neos-4387871-tavua": (29.9236, 21.2), "p200x1188c": (15078., .46), "tr12-30": (130177.2, .30)}
D = [json.loads(l) for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sec_sel_1t.jsonl"))]
B = {p: min(d["obj"] for d in D if d["p"] == p) for p in {d["p"] for d in D}}
L, n0, n1 = [], 0, 0
for d in (d for d in D if d["arm"] == "def"):
    p, v = d["p"], V.get(d["p"]); a = min(d["time"], 60) if d["status"] == "optimal" else 60
    b = a if not v else .6 if p == "p200x1188c" else min(60, a + v[1])
    ok = d["status"] == "optimal"; n0 += ok; n1 += ok and (b < 60); L.append(math.log((b + 10) / (a + 10)))
    if v: print(f"{p:20} 種{d['seed']} {a:5.1f} → {b:5.1f}", "" if ok else f" 残り {(B[p] - max(d['bound'], v[0])) / (B[p] - d['bound']):.3f}")
print("比 %.3f 解けた %d → %d" % (math.exp(sum(L) / len(L)), n0, n1))

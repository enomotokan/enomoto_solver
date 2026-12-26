"""51 問の根の LP (当方の前処理の後) で既定と HARRIS_D=1 を比べる: python hdtab.py。比は HARRIS_D / 既定。時間切れ・失敗は 150 秒と数える"""
import json, math, os
W = os.path.dirname(os.path.abspath(__file__)); D = {}
for r in map(json.loads, open(f"{W}/hd51.jsonl")): D.setdefault(r["lp"], {})["h" if r["env"] else "d"] = r
SEL = {"dano3_3", "square41", "neos-5104907-jarama", "neos-4532248-waihi"}
ok = lambda r: r.get("status") == "Optimal"
gm = lambda l: (lambda m, s: f"{math.exp(m):.3f} [{math.exp(m - 2 * s):.3f}, {math.exp(m + 2 * s):.3f}] n={len(l)}")(sum(l) / len(l), math.sqrt(sum((x - sum(l) / len(l)) ** 2 for x in l) / (len(l) - 1) / len(l)))
R = []
for p, d in D.items():
    a, b = d.get("d"), d.get("h")
    if not a or not b or "err" in a or "err" in b: print("欠け", p, d); continue
    ta, tb = (r["secs"] if ok(r) else 150 for r in (a, b)); R.append((math.log((tb + 1) / (ta + 1)), p, a, b, ok(a) and ok(b)))
for q, p, a, b, o in sorted(R): print(f"{p:28} {a['status'][:9]:9} {a['iters']:>7} {a['secs']:6.1f} | {b['status'][:9]:9} {b['iters']:>7} {b['secs']:6.1f} | 反復 {b['iters'] / a['iters']:.2f} 秒 {math.exp(q):.2f}", "" if not (ok(a) and ok(b)) or abs(float(a["rest"].split("obj=")[1]) - float(b["rest"].split("obj=")[1])) < 1e-5 * (1 + abs(float(a["rest"].split("obj=")[1]))) else "値違い")
for t, f in (("全部", lambda p: True), ("選んだ 4 問を除く", lambda p: p not in SEL)):
    X = [r for r in R if f(r[1])]; print(t, "秒", gm([r[0] for r in X]), "両方解けた反復", gm([math.log(r[3]["iters"] / r[2]["iters"]) for r in X if r[4]]), "解けた", sum(ok(r[2]) for r in X), "→", sum(ok(r[3]) for r in X), "速いほうを取ると (秒)", gm([min(0, r[0]) for r in X]))

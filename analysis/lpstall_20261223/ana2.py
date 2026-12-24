"""=2 の結果の表: python3 ana2.py (このディレクトリで)。
res2_pick (直列、切・=2) の秒の比と道筋、res2_p58・res2_coll (4 つ同時、秒は比べない) の発動の一覧と、切 (res_dry_*) との道筋の照合。"""
import json, math
rd = lambda f: [json.loads(l) for l in open(f)]
S = lambda r: r["status"] == "optimal"
P = lambda r: (r["nodes"], r["it"])
D = {}
for r in rd("res2_pick.jsonl"): D[r["problem"], r["seed"], r["arm"]] = r
print("== pick: 問題 種 切の秒 =2 の秒 比(秒+10) ノード 切/=2 発動(本体+仕上げ) 照合落ち 切/=2 道筋"); L = {}
for (p, s, a) in sorted(D):
    if a != "off": continue
    o, n = D[p, s, "off"], D[p, s, "on"]
    t = lambda r: r["time"] if S(r) else r["tl"]
    q = (t(n) + 10) / (t(o) + 10); L.setdefault(p, []).append(q)
    bad = S(o) and S(n) and abs(o["objective"] - n["objective"]) > 1e-6 * max(1, abs(o["objective"]))
    print(f"  {p} {s} {t(o):.1f}{'' if S(o) else '*'} {t(n):.1f}{'' if S(n) else '*'} {q:.3f} {o['nodes']}/{n['nodes']} {n['fired'][0]}+{n['fired'][1]} {o['pd'][0]}/{n['pd'][0]} {'同じ' if P(o) == P(n) else '違う'}{' 目的値の食い違い' if bad else ''}")
g = lambda v: math.exp(sum(map(math.log, v)) / len(v))
for p, v in L.items(): print(f"  {p}: {g(v):.3f}")
print(f"  全体: {g([x for v in L.values() for x in v]):.3f}")
for a, b in (("res2_p58.jsonl", "res_dry_p58.jsonl"), ("res2_coll.jsonl", "res_dry_coll.jsonl")):
    N = {r["problem"]: r for r in rd(a)}; O = {r["problem"]: r for r in rd(b)}
    f = lambda r: r["fired"][0] + r["fired"][1] if r["fired"] else None
    print(f"== {a}: {len(N)} 問、解けた =2/切 {sum(map(S, N.values()))}/{sum(map(S, O.values()))}、照合落ち =2/切 {sum(r['pd'][0] for r in N.values() if r['pd'])}/{sum(r['pd'][0] for r in O.values() if r['pd'])}、ログなし {[p for p in N if f(N[p]) is None]}")
    print("  発動:", [(p, f(N[p]), N[p]["status"], "行残し", N[p]["pd"][3]) for p in N if f(N[p])], "延べ", sum(f(r) or 0 for r in N.values()))
    both = [p for p in N if S(N[p]) and S(O[p])]; q0 = [p for p in both if not f(N[p])]
    print(f"  発動なし・両方解けた {len(q0)} 問、道筋の違い {[p for p in q0 if P(N[p]) != P(O[p])]}")
    print("  発動あり・両方解けた:", [(p, O[p]["nodes"], N[p]["nodes"]) for p in both if f(N[p])])
    print("  目的値の食い違い:", [p for p in both if abs(N[p]["objective"] - O[p]["objective"]) > 1e-6 * max(1, abs(O[p]["objective"]))])
    print("  片方だけ解けた:", [(p, O[p]["status"], N[p]["status"]) for p in N if S(N[p]) != S(O[p])])

"""P58 3 腕の種 1・2 をまとめる: 比は (秒 + 1) の幾何平均 (種を問題の中で平均し、問題で bootstrap 1 万回)。python3 ab3_pool.py"""
import json, math, random
lim = 300.0; ok = lambda x: x["status"] in ("optimal", "infeasible", "unbounded"); sec = lambda x: min(x["time"], lim) if ok(x) else lim
G = {"1T": [["res_p58_3arm_t1_s1_FMjE.jsonl", "res_p58_3arm_t1_s1_GU3W.jsonl"], ["res_p58_3arm_t1_s2_FMjE.jsonl"]], "4T": [["res_p58_3arm_t4_s1_JJTM.jsonl"], ["res_p58_3arm_t4_s2_Eug.jsonl"]]}
for t, seeds in G.items():
    D = []
    for fs in seeds:
        R = {}
        for f in fs:
            for r in map(json.loads, open(f)): R.setdefault(r["problem"], {})[r["tag"].split("_")[-1]] = r["result"]
        D.append(R)
    bad = [(i + 1, p) for i, R in enumerate(D) for p, d in R.items() if (z := [x["objective"] for x in d.values() if ok(x) and x.get("objective") is not None]) and max(z) - min(z) > 1e-4 * max(1, abs(z[0]))]
    P = [p for p in D[0] if all(len(R.get(p, {})) == 3 for R in D)]
    print(f"## {t}: {len(P)} 問 × {len(D)} 種、目的値の食い違い {bad}、解けた数", {a: sum(ok(R[p][a]) for R in D for p in P) for a in ("def", "hb", "c12")})
    for a in ("hb", "c12"):
        L = [sum(math.log((sec(R[p][a]) + 1) / (sec(R[p]["def"]) + 1)) for R in D) / len(D) for p in P]
        rng = random.Random(1); B = sorted(sum(rng.choices(L, k=len(L))) / len(L) for _ in range(10000))
        print(f"  {a}: 比 {math.exp(sum(L) / len(L)):.3f} [{math.exp(B[250]):.3f}, {math.exp(B[9749]):.3f}]")
        for w, s in (("落ちた", 1), ("増えた", -1)):
            print(f"    {w}:", [(p, i + 1) for i, R in enumerate(D) for p in P if s * (ok(R[p]["def"]) - ok(R[p][a])) > 0])
        print("    両方の種で 1.2 倍以上遅い:", [p for p in P if all((sec(R[p][a]) + 1) / (sec(R[p]["def"]) + 1) > 1.2 for R in D)], "速い:", [p for p in P if all((sec(R[p][a]) + 1) / (sec(R[p]["def"]) + 1) < 1 / 1.2 for R in D)])

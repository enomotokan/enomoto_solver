"""sec_vb.py の結果の表と判定 (14 節の線): python sectab.py 出力.jsonl... """
import collections, json, math, sys
for f in sys.argv[1:]:
    D = collections.defaultdict(dict)
    for l in open(f): d = json.loads(l); D[d["p"], d["s"]][d["a"]] = d
    A = [a for a in dict.fromkeys(a for v in D.values() for a in v) if a != "-"]; A.sort(); n = collections.Counter(); R = collections.defaultdict(list); ok = lambda r: r.get("status") == "optimal"
    print(f"\n### {f}\n| 問題 | 秒 切 | " + " | ".join(f"`{a}` 秒 (比) 終わりの下界 判定" for a in A) + " | 終わりの下界 切 |\n|---|---|" + "---|" * (len(A) + 1))
    for (p, s), v in D.items():
        if "-" not in v or any(a not in v for a in A): continue
        o = v["-"]; c = []; n["-", "解"] += ok(o); objs = [r["objective"] for r in v.values() if r.get("objective") is not None]; best = min(objs, key=lambda z: abs(z - o["bound"])) if objs else None
        for a in A:
            r = v[a]; q = (r["time"] + 1) / (o["time"] + 1); R[a].append(q); n[a, "解"] += ok(r)
            if ok(r) != ok(o): j = "良い" if ok(r) else "悪い"
            elif ok(r): j = "良い" if q <= .9 else "悪い" if q >= 1.11 else "同じ"
            else: g, h = abs(best - o["bound"]), abs(best - r["bound"]); j = "良い" if h <= .9 * g else "悪い" if h >= 1.1 * g else "同じ"
            n[a, j] += 1; c.append(f"{r['time']:.1f} ({q:.2f}) {r['bound']:.8g} {j}")
        print(f"| {p} | {o['time']:.1f} | " + " | ".join(c) + f" | {o['bound']:.8g} |")
    for a in A: print(f"- `{a}`: 良い {n[a, '良い']}・悪い {n[a, '悪い']}・同じ {n[a, '同じ']}、解けた数 {n['-', '解']} → {n[a, '解']}、(秒 + 1) の比の幾何平均 {math.exp(sum(map(math.log, R[a])) / max(1, len(R[a]))):.3f}")

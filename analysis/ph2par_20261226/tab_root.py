"""根の比べの表。python3 tab_root.py [res_root.jsonl]。差 = (上限 0.3 の根の下界 − 今の既定) ÷ 1 段目の後の伸び (今の既定の根の下界 − 根の LP) の %、CPU は根のループの終わりまで"""
import json, sys, collections, math
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "res_root.jsonl")]
d = collections.defaultdict(dict)
for r in R: d[(r["p"], r["s"])][r["arm"]] = r
m = lambda v: sum(v) / len(v); rows = []
for p in dict.fromkeys(r["p"] for r in R):
    V = [v for (q, s), v in sorted(d.items()) if q == p and len(v) == 2 and all("root" in x for x in v.values())]
    if not V: print("値なし", p); continue
    D = [100 * (v["h3"]["root"] - v["def"]["root"]) / max(1e-9, abs(v["def"]["root"] - v["def"]["lp0"])) for v in V]
    f = lambda a, k, V=V: m([v[a][k] for v in V])
    rows.append((m(D), p, V, D, f))
rows.sort(key=lambda r: -r[0])
print("| 問題 | 2 段目 | 根の LP | 根の下界 既定 | 上限 0.3 | 差 (伸びの %、種 1/2/3) | CPU 秒 既定 → 0.3 | 足した本数 | 終わりの LP の行 | 周 |\n|---|---|---|---|---|---|---|---|---|---|")
for x, p, V, D, f in rows:
    print(f"| {p} | {sum(v['def']['ph2'] for v in V)}/{len(V)} | {V[0]['def']['lp0']:.6g} | {f('def','root'):.6g} | {f('h3','root'):.6g} | {x:+.2f} ({' / '.join(f'{t:+.2f}' for t in D)}) | {f('def','cpu'):.1f} → {f('h3','cpu'):.1f} | {f('def','added'):.0f} → {f('h3','added'):.0f} | {f('def','rows'):.0f} → {f('h3','rows'):.0f} | {f('def','rounds'):.0f} → {f('h3','rounds'):.0f} |")
E2 = [r for r in rows if any(v["def"]["ph2"] for v in r[2])]
print(f"\n2 段目に入る {len(E2)} 問: 差の平均 {m([r[0] for r in E2]):+.2f}、中央 {sorted(r[0] for r in E2)[len(E2)//2]:+.2f}、0.3 が良い (> +0.5) {sum(r[0] > .5 for r in E2)}・悪い (< -0.5) {sum(r[0] < -.5 for r in E2)}、CPU の比 (0.3 ÷ 既定、幾何) {math.exp(m([math.log(r[4]('h3','cpu') / r[4]('def','cpu')) for r in E2])):.3f}")

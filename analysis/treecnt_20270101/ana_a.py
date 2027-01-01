"""A の集計: python3 ana_a.py → 表 2 つ (count・tree)。線は README 0 節。"""
import json, statistics as st
from common import D
from probs import ALL, GROUP
C = {r["problem"]: r for r in map(json.loads, open(D / "gub_count.jsonl"))}
print("| 問題 | 群 | 節 | 組の数 (gub/和/整数) | 当たりの節 | 割合 | 当たりの小さい側 (組 / 列、根の隙間の %) | 積も大きい節 | 当たりの種類 |\n|---|---|---|---|---|---|---|---|---|"); hits = []
for p in ALL:
    r = C.get(p)
    if not r or "nodes" not in r: print(f"| {p} | {GROUP[p]} | — | {(r or {}).get('err', '書き出しなし')} | | | | | |"); continue
    N = r["nodes"]; H = [v for v in N if v["g"] and min(v["g"][:2]) >= 1.5 * min(v["c"]) and min(v["g"][:2]) >= 0.005]; e = 1e-6
    W = [v for v in N if v["g"] and max(v["g"][0], e) * max(v["g"][1], e) > 1.0001 * max(v["c"][0], e) * max(v["c"][1], e)]; k = {}
    for v in H: t = v["g"][2].split()[0]; k[t] = k.get(t, 0) + 1
    q = len(H) / max(1, len(N)); hits += [p] * (q >= 0.2 and len(N) >= 5)
    m = f"{100 * st.median(min(v['g'][:2]) for v in H):.2f} / {100 * st.median(min(v['c']) for v in H):.2f}" if H else "—"
    print(f"| {p} | {GROUP[p]} | {len(N)} | {r['ngub']}/{r['nsum']}/{r['nint']} | {len(H)} | {100 * q:.0f}% | {m} | {len(W)} | {k or ''} |")
print("\n2 割以上:", len(hits), hits, "対照でない:", sum(GROUP[p] != "対照" for p in hits))
try: T = [json.loads(l) for l in open(D / "gub_tree.jsonl")]
except FileNotFoundError: T = []
R = {}
for r in T: R.setdefault((r["problem"], r["seed"]), {})[r.get("arm", "err")] = r
def need(c, t): return next((i + 1 for i, v in enumerate(c) if v >= t - 1e-9), None)
print("\n| 問題 | 種 | 節 C20/C40/G | 閉じた割合 C20/C40/G (%) | 比べた下界 (%) | そこまでの節 C40 → G | 比 | C20 → G の比 | LP の反復の比 (G/C40、全体) | 使った分枝 (G) |\n|---|---|---|---|---|---|---|---|---|---|"); good = {}
for p in ALL:
    for s in (1, 2):
        a = R.get((p, s))
        if not a or "G" not in a: continue
        c = {k: a[k]["curve"] for k in ("C20", "C40", "G")}; f = {k: (v[-1] if v else 0) for k, v in c.items()}
        def cmp(x):
            t = min(f[x], f["G"]); 
            if t < 1e-4: return None, None, None
            i, j = need(c[x], t), need(c["G"], t); return t, (i, j), j / i
        t, ij, q = cmp("C40"); _, _, q2 = cmp("C20")
        if q is not None: good.setdefault(p, []).append(q)
        print(f"| {p} | {s} | {'/'.join(str(a[k]['done']) for k in c)} | {'/'.join(f'{100 * f[k]:.1f}' for k in c)} | {'—' if t is None else f'{100 * t:.1f}'} | {'動かず' if t is None else f'{ij[0]} → {ij[1]}'} | {'' if q is None else f'{q:.2f}'} | {'' if q2 is None else f'{q2:.2f}'} | {a['G']['iters'] / max(1, a['C40']['iters']):.2f} | {a['G']['use']} |")
g = [p for p, v in good.items() if max(v) <= 0.8]; b = [p for p, v in good.items() if min(v) >= 1.25]
print("\nノード 2 割以上減 (測った種すべて):", len(g), g, "\n25% 以上増:", len(b), b)

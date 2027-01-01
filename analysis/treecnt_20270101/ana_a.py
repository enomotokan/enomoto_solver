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
ARMS = ("C", "CR", "MIX"); good = {"CR": {}, "MIX": {}}
print("\n| 問題 | 群 | 種 | 節 C/CR/MIX | 閉じた割合 (%) | 同じ下界までの節の比 CR/C・MIX/C | 節の LP の反復/節 C/CR/MIX | 使った分枝 CR・MIX |\n|---|---|---|---|---|---|---|---|")
for p in ALL:
    for s in (1, 2):
        a = R.get((p, s))
        if not a or any(k not in a for k in ARMS): continue
        c = {k: a[k]["curve"] for k in ARMS}; f = {k: (v[-1] if v else 0) for k, v in c.items()}; q = []
        for x in ("CR", "MIX"):
            t = min(f["C"], f[x])
            if t < 1e-4: q.append("動かず" if max(f["C"], f[x]) < 1e-4 else "C だけ動く" if f["C"] > f[x] else f"{x} だけ動く"); continue
            v = need(c[x], t) / need(c["C"], t); good[x].setdefault(p, []).append(v); q.append(f"{v:.2f}")
        print(f"| {p} | {GROUP[p]} | {s} | {'/'.join(str(a[k]['done']) for k in ARMS)} | {' / '.join(f'{100 * f[k]:.1f}' for k in ARMS)} | {' ・ '.join(q)} | {'/'.join(f'{a[k]['nodeit'] / max(1, a[k]['done']):.0f}' for k in ARMS)} | {a['CR']['use']} ・ {a['MIX']['use']} |")
for x, d in good.items():
    g = [p for p, v in d.items() if max(v) <= 0.8]; b = [p for p, v in d.items() if min(v) >= 1.25]; print(f"\n{x}: ノード 2 割以上減 (測った種すべて) {len(g)} {g}\n  25% 以上増 {len(b)} {b}")

"""python3 sum.py 出力.jsonl: README 2 節の線で数える"""
import json, sys, os, math, collections
R = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../.."); O = {}
for l in open(R + "/scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) == 3 and t[0] in ("=opt=", "=best="): O[t[1]] = float(t[2])
G = collections.defaultdict(dict)
for l in open(sys.argv[1]): r = json.loads(l); G[r["p"], r["seed"]][r["arm"]] = r
gap = lambda p, v: 1.0 if v is None else min(1.0, abs(v - O[p]) / max(abs(v), abs(O[p]), 1e-9)); fs = lambda r: max(0.01, r["first"] if r["first"] is not None else r["tl"]); n = lambda v: "-" if v is None else f"{v:.6g}"
good, bad, L, N, S, bf = [], [], [], [], [], []; print("| 問題 | 種 | 最初の解の秒 d1・d2 / e | 値 d1・d2 / e | 終わりの秒 d1・d2 / e | |\n|---|---|---|---|---|---|")
for (p, s), A in sorted(G.items()):
    if len(A) < 3: continue
    a, b, e = A["d1"], A["d2"], A["e"]; ga, gb, ge = (gap(p, r["obj"]) if p in O else 1.0 for r in (a, b, e)); w = abs(ga - gb); m = "**良**" if ge < min(ga, gb) - w - 1e-4 else "**悪**" if ge > max(ga, gb) + w + 1e-4 else ""
    good += [(p, s)] if "良" in m else []; bad += [(p, s)] if "悪" in m else []; L.append(math.log(fs(e) / math.sqrt(fs(a) * fs(b)))); N.append(math.log(fs(a) / fs(b))); S.append(((a["time"] + 1) * (b["time"] + 1), (e["time"] + 1)))
    print(f"| {p} | {s} | {n(a['first'])}・{n(b['first'])} / {n(e['first'])} | {n(a['obj'])}・{n(b['obj'])} / {n(e['obj'])} | {a['time']:.0f}・{b['time']:.0f} / {e['time']:.0f} | {m} |")
g = lambda v: math.exp(sum(v) / len(v)); un = lambda a: sum(A[a]["obj"] is None for A in G.values() if len(A) == 3); so = lambda a: sum(A[a]["status"] == "optimal" for A in G.values() if len(A) == 3)
print(f"\n組 {len(L)}: 最初の解の秒の比 {g(L):.3f} (揺れ d1/d2 {g(N):.3f})、秒の比 (sgm 1) {g([math.log(e / math.sqrt(d)) for d, e in S]):.3f}、解なし d1 {un('d1')} d2 {un('d2')} e {un('e')}、解けた d1 {so('d1')} d2 {so('d2')} e {so('e')}\n良い組 {len(good)}: {good}\n悪い組 {len(bad)}: {bad}\n最適値の表にない: {sorted({p for p, _ in G if p not in O})}")

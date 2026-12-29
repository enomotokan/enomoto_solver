"""交互の試作 (al) と今の既定 (def) を並べた lp240_alt.jsonl のまとめ: python3 lp240_altcmp.py [出力.jsonl] [腕]。明示の内点法 (xo) の秒は lp240.jsonl (別の時の計測) から引く"""
import json, math, re, sys
from pathlib import Path
H = Path(__file__).parent; F = sys.argv[1] if len(sys.argv) > 1 else "lp240_alt.jsonl"; B = sys.argv[2] if len(sys.argv) > 2 else "al"
d = {}
for l in open(H / F): r = json.loads(l); d.setdefault(r["p"], {})[r["arm"]] = r
for l in open(H / "lp240.jsonl"):
    r = json.loads(l)
    if r["arm"] == "xo" and r["p"] in d: d[r["p"]]["xo"] = r
ok = lambda r: r["st"].lower() in ("optimal", "infeasible", "unbounded"); t = lambda r: min(r["t"], float(r["tl"])) if ok(r) else float(r["tl"])
P = {p: v for p, v in d.items() if {"def", B, "xo"} <= set(v)}
g = lambda Q, f, s: math.exp(sum(math.log((f(v) + s) / (t(v["def"]) + s)) for v in Q) / len(Q)) if Q else float("nan")
best = lambda v: min(t(v["def"]), t(v["xo"]))
for n, lo, hi in (("全部", 0, 1e9), ("1 秒未満", 0, 1), ("1〜30 秒", 1, 30), ("30 秒超", 30, 1e9)):
    Q = [v for v in P.values() if lo <= best(v) < hi]
    print(n, len(Q), f"{B}/def {g(Q, lambda v: t(v[B]), 1):.3f} {g(Q, lambda v: t(v[B]), 10):.3f} 理想 {g(Q, best, 1):.3f} {g(Q, best, 10):.3f} 解けた def {sum(ok(v['def']) for v in Q)} {B} {sum(ok(v[B]) for v in Q)}")
print("食い違い", [p for p, v in P.items() if ok(v["def"]) and ok(v[B]) and (v["def"]["st"] != v[B]["st"] or abs(v["def"]["obj"] - v[B]["obj"]) > 1e-6 * max(1, abs(v["def"]["obj"])))])
print("片方だけ解けた", [(p, "def" if ok(v["def"]) else B) for p, v in P.items() if ok(v["def"]) != ok(v[B])], "交互に入った", sum(bool(v[B].get("alt")) for v in P.values()))
S = [0.0] * 4; q = []
for p, v in P.items():
    for x in v[B].get("alt", []):
        m = re.search(r"two-phase (\S+?), .*work ipm (\S+) two-phase (\S+), (\d+) switches, held ipm (\S+)s two-phase (\S+)s", x)
        w = [float(m[i].rstrip("s")) for i in (2, 3, 5, 6)]
        if w[2] > 1 and w[3] > 1 and min(w[:2]) > 0: q.append((w[2] / w[0] * 1e9, w[3] / w[1] * 1e9, p))
med = lambda a: sorted(a)[len(a) // 2] if a else None
print("1e9 手間あたりの秒 (両側とも 1 秒超): 内点法側の中央", med([x[0] for x in q]), "二段解法側", med([x[1] for x in q]), "比の広がり", [round(sorted(x[0] / x[1] for x in q)[int(len(q) * k)], 2) for k in (0.1, 0.25, 0.5, 0.75, 0.9)] if q else "")
for p, v in sorted(P.items(), key=lambda x: (t(x[1][B]) + 1) / (t(x[1]["def"]) + 1)):
    if max(t(v["def"]), t(v[B])) >= 2 and not 0.8 < (t(v[B]) + 1) / (t(v["def"]) + 1) < 1.25: print(f"{p} def {t(v['def']):.1f} {B} {t(v[B]):.1f} xo {t(v['xo']):.1f}", *(re.sub(r"ipm thread at |two-phase |work ", "", x)[:140] for x in v[B].get("alt", [])[-1:]))

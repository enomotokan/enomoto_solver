"""秒の比べの判定 (README 0.0.3): python3.13 secsum.py → 組 × 種の比、解けた回、切れどうしの隙間、後から足した種の表"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent; S = json.load(open(D / "sets.json")); X = {}
for f in sorted(D.glob("sec_s*.jsonl")):
    for r in map(json.loads, open(f)):
        if r["ver"] == "fb47c52a": X[r["p"], r["seed"], r["arm"]] = r
sg = lambda r: max(1., r["sec"] if r["st"] == "optimal" else 300.); gm = lambda q: math.exp(sum(math.log((sg(b) + 1) / (sg(a) + 1)) for a, b in q) / len(q))
pair = lambda p, ss: [(X[p, s, "base"], X[p, s, "capam"]) for s in ss if (p, s, "base") in X and (p, s, "capam") in X]
for g in ("sec_hit", "sec_miss"):
    for ss in ((1,), (2,), (3,), (1, 2, 3)):
        q = [t for p in S[g] for t in pair(p, ss)]; print(g, "種", ss, len(q), "組 比 %.3f" % gm(q), "解けた", sum(a["st"] == "optimal" for a, _ in q), "→", sum(b["st"] == "optimal" for _, b in q))
gap = lambda r: 100 * abs(r["obj"] - r["bound"]) / max(abs(r["obj"]), abs(r["bound"])) if r["obj"] is not None and r["bound"] is not None else 100
print("切れどうしの終わりの隙間 % (種 1〜3、元 → am)")
for p in S["sec_hit"] + S["sec_miss"]:
    q = [(a, b) for a, b in pair(p, (1, 2, 3)) if a["st"] != "optimal" and b["st"] != "optimal"]
    if q: print(" ", p, ", ".join(f"{gap(a):.2f} → {gap(b):.2f}" for a, b in q))
print("後から足した種 4〜7")
for p in S["sec_hit"] + S["sec_miss"]:
    q = pair(p, (4, 5, 6, 7))
    if q: print(" ", p, "比 %.3f" % gm(q), "7 種では %.3f" % gm(pair(p, range(1, 8))), "am が速い種", sum(sg(b) < sg(a) for a, b in pair(p, range(1, 8))), "/", len(pair(p, range(1, 8))))

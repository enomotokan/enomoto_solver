"""経路のカットが根で閉じた分に占める割合 (gapnow_20261223/vbcount の既定、fam の 3 つ目。種 1 は vb しか無いので種 2・3 の def、無ければ種 1 の vb) を、HiGHS に負けている問題で数える。python3 fam240.py"""
import contextlib, io, json
with contextlib.redirect_stdout(io.StringIO()): import count240 as C
F = {}
for f, a in (("res.jsonl", "vb"), ("res_s2.jsonl", "def"), ("res_s3.jsonl", "def")):
    for l in open(C.A / "gapnow_20261223/vbcount" / f):
        r = json.loads(l)
        if r["problem"] in C.ALL and r.get(a, {}).get("fam"): F.setdefault(r["problem"], {})[f] = r[a]["fam"]
sh = {p: C.mean(sum(x[2] for k, x in m.items() if k in ("path", "path_highs")) for m in v.values()) for p, v in F.items()}
big = {p for p in C.L if (C.t(C.O[p]) + 10) / (C.t(C.H[p]) + 10) >= 1.5}
for c in (5, 20, 50): print(f"経路が閉じた分の {c}% 以上: 240 問中", sum(x >= c for x in sh.values()), "負け", sum(sh.get(p, 0) >= c for p in C.L), "1.5 倍以上の負け", sum(sh.get(p, 0) >= c for p in big))
for p in sorted(C.L, key=lambda p: -sh.get(p, 0)):
    if sh.get(p, 0) >= 5: print(f"  {p:26s} 経路 {sh[p]:.0f}% 当方 {C.t(C.O[p]):.0f} HiGHS {C.t(C.H[p]):.0f} {'1.5 倍以上' if p in big else ''}")

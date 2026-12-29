"""jobs_f.json の組 (同点の続き 切 / 入) を res.jsonl から拾い、比 (秒+10 の相乗平均、時間切れは上限の秒) を出す。"""
import json, math, pathlib, statistics as s
D = pathlib.Path(__file__).parent
J = {tuple(j[:6]) for j in json.load(open(D / "jobs_f.json"))}
R = {}
for r in map(json.loads, open(D / "res.jsonl")):
    k = (r["p"], r["th"], r["seed"], r["k"], r["tl"], r["arm"])
    if k in J: R.setdefault(k[:5], {})[r["arm"].endswith("tg2")] = r
g = {}
for k, d in sorted(R.items()):
    if len(d) < 2: print("片方だけ", k); continue
    a, b = d[False], d[True]
    f = lambda r: min(r["time"], k[4]) if r["status"] == "optimal" else k[4]
    x = math.log((f(b) + 10) / (f(a) + 10))
    print(*k, a["status"], b["status"], f"{f(a):.1f}→{f(b):.1f}", f"{math.exp(x):.3f}", "ノード", a["nodes"], b["nodes"], "根", *(round(r["root_bound"] or 0, 1) for r in (a, b)), "下界", *(round(r["bound"] or 0, 2) for r in (a, b)), "値", a["objective"], b["objective"])
    for n in (k[0], k[0] + (" 元" if k[3] == 0 else " 並べ替え")): g.setdefault((n, k[1]), []).append((x, a["status"] == "optimal", b["status"] == "optimal"))
print()
for k, v in sorted(g.items()):
    xs = [z[0] for z in v]
    print(*k, "組", len(v), f"比 {math.exp(s.mean(xs)):.3f}", f"±2SE {2 * s.stdev(xs) / len(xs) ** .5 if len(xs) > 1 else 0:.3f}", "速い", sum(x < -.02 for x in xs), "遅い", sum(x > .02 for x in xs), "解けた", sum(z[1] for z in v), "→", sum(z[2] for z in v))
for th in (1, 4):
    m = [s.mean(z[0] for z in v) for k, v in g.items() if k[1] == th and " " not in k[0]]
    print(th, "T 問題を同じ重みで", len(m), f"{math.exp(s.mean(m)):.3f}")

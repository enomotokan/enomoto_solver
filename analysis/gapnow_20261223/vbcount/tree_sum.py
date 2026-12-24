"""tree.jsonl の集計: PYTHONDONTWRITEBYTECODE=1 python3 tree_sum.py 。比は vb ÷ def の幾何平均 (問題ごとに種を平均してから問題で平均)。
時間切れは 300 秒として数える。机上の比 = 「1 周ずつ試して、界の伸び ÷ 分離の手間の大きい方を続ける」(rule.py、k=1) を種ごとの根の数えで判断し、
続ける問題は vb、やめる問題は def + vb の 1 周。「両方」は続ける問題にも def の 1 周を足した値 (本当に両方を試すときの手間)。
1 周の手間は根の数えのログ (/home/user/gapnow_vb) の「最初の根の LP の終わり」から「cut round 0」までの秒 (手間は 1 秒 = 1e9)。"""
import contextlib, io, json, re, sys
from collections import defaultdict
from math import exp, log
from pathlib import Path
from statistics import mean
sys.argv = sys.argv[:1]
with contextlib.redirect_stdout(io.StringIO()): import rule as Q
D = Path(__file__).resolve().parent; L = Path("/home/user/gapnow_vb"); OPT = {}
for l in open(D.parents[1] / "coll2017_20261219/raw/miplib2017-v38.solu"):
    x = l.split()
    if x and x[0] == "=opt=": OPT[x[1]] = float(x[2])
B = {s: {r["problem"]: r for r in map(json.loads, open(D / f))} for s, f in ((1, "res.jsonl"), (2, "res_s2.jsonl"), (3, "res_s3.jsonl"))}
def lap(p, a, s):
    t = (L / ("" if s == 1 else f"s{s}") / f"{p}_{a}.err").read_text(errors="replace")
    x = re.search(r"^MIP: root LP \S+ \(\d+ iters, (\S+)s\)", t, re.M)
    y = re.search(r"cut round 0: .*\((\d[\d.]*)s\)", t[x.end():]) if x else None
    return max(float(y[1]) - float(x[1]), 0) if y else 0.0
R = [r for r in map(json.loads, open(D / "tree.jsonl"))]; W = defaultdict(dict)
for r in R:
    p, s, d, v = r["problem"], r["seed"], r["def"], r["vb"]; go = Q.RULES["両方を試す: 界の伸び÷分離の手間"](B[s][p], 1); lv, ld = lap(p, "vb", s), lap(p, "def", s)
    r["go"] = go; sec = lambda x: min(x["time"] or 300, 300) + 10
    r["rs"] = sec(v) / sec(d); r["rt"] = v["ticks"] / d["ticks"] if v["ticks"] and d["ticks"] else None
    r["ds"] = r["rs"] if go else (sec(d) + lv) / sec(d); r["bs"] = r["rs"] + ld / sec(d) if go else r["ds"]
    if r["rt"]: r["dt"] = r["rt"] if go else 1 + lv * 1e9 / d["ticks"]; r["bt"] = r["rt"] + ld * 1e9 / d["ticks"] if go else r["dt"]
    W[p][s] = r
    for a in (d, v):
        o = OPT.get(p)
        if a["rc"] or a["status"] not in ("optimal", "time_limit"): print("要確認", p, s, a)
        if o is not None and a["status"] == "optimal" and abs(a["objective"] - o) > 1e-4 * max(1, abs(o)): print("最適値と違う", p, s, a["objective"], o)
        if o is not None and a["bound"] is not None and a["bound"] > o + 1e-5 * max(1, abs(o)) and p not in (): print("下界が最適を越す (最小化なら誤り)", p, s, a["bound"], o)
print(f"{'問題':24s} 組   種ごと: def 秒→vb 秒 (手間の比, 続=決め方で続ける)")
for p, v in W.items():
    print(f"{p:24s} {v[min(v)]['group']:4s}", " | ".join(f"{r['def']['time']:.1f}{'TL' if r['def']['status']!='optimal' else ''}→{r['vb']['time']:.1f}{'TL' if r['vb']['status']!='optimal' else ''} ({r['rt'] or 0:.2f}{', 続' if r['go'] else ''})" for _, r in sorted(v.items())))
def g(sel, k):
    m = [mean(log(r[k]) for r in v.values() if r.get(k)) for p, v in W.items() if sel(p, v) and any(r.get(k) for r in v.values())]; return f"{exp(mean(m)):.3f}" if m else "-"
print("\n組 | 問題 | 秒+10 の比 | 手間の比 | 机上 秒 | 机上 手間 | 両方 秒 | 両方 手間")
for n, no in (("", ()), ("、595904 を除く", ("neos-595904",))):
    for t, gr in (("上がる組", ("up",)), ("下がる組", ("down",)), ("全部", ("up", "down"))):
        sel = lambda p, v: v[min(v)]["group"] in gr and p not in no
        print(f"{t}{n} | {sum(sel(p, v) for p, v in W.items())} |", " | ".join(g(sel, k) for k in ("rs", "rt", "ds", "dt", "bs", "bt")))
print("種ごと (全部、秒 / 手間)", {s: [f"{exp(mean(log(r[k]) for r in R if r['seed'] == s and r.get(k))):.3f}" for k in ("rs", "rt")] for s in (1, 2, 3) if any(r["seed"] == s for r in R)})
print("\n両腕とも時間切れ: 残りギャップの界 (def→vb)、目的値 (def→vb)、最適")
for r in R:
    if r["def"]["status"] == r["vb"]["status"] == "time_limit": print(f"{r['problem']:24s} s{r['seed']} {r['def']['bound']:.7g}→{r['vb']['bound']:.7g}  {r['def']['objective']}→{r['vb']['objective']}  {OPT.get(r['problem'])}")

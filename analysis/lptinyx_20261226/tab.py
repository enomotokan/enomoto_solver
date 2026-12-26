"""lptinyx の表: python3 tab.py <結果.jsonl> ...。比は tiny / def の (秒+10) の相乗平均 (時間切れは上限の秒)、区間は問題で引き直す bootstrap の 95%。
問題ごとに: 状態・秒・根の LP の秒・上限の時点の下界と解・最大 RSS。答えの食い違い (最適値の違い、解が相手の下界を破る) も出す。"""
import json, math, random, sys, collections
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); a, th = r["tag"].split("_"); R[(th, r["seed"])].setdefault(r["problem"], {})["tiny" if a == "root" else a] = r
ok = lambda r: r["result"].get("status") in ("optimal", "infeasible")
sec = lambda r: min(r["result"].get("time") or r["tl"], r["tl"]) if ok(r) else r["tl"]
f = lambda v, k=".6g": "-" if v is None else format(v, k)
for (th, s), P in sorted(R.items()):
    ps = [p for p, a in P.items() if "def" in a and "tiny" in a]
    v = [math.log((sec(P[p]["tiny"]) + 10) / (sec(P[p]["def"]) + 10)) for p in ps]
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000)) if v else [0]
    sd = sum(ok(P[p]["def"]) for p in ps); st = sum(ok(P[p]["tiny"]) for p in ps)
    print(f"== {th} 種 {s}: {len(ps)} 問、tiny/def {math.exp(sum(v)/len(v)) if v else float('nan'):.3f} [{math.exp(b[int(0.025*len(b))]):.3f}, {math.exp(b[int(0.975*len(b))-1]):.3f}]、解けた数 def {sd} → tiny {st}")
    bad = []
    for p in ps:
        d, t = P[p]["def"]["result"], P[p]["tiny"]["result"]
        if ok(P[p]["def"]) and ok(P[p]["tiny"]) and d.get("objective") is not None and t.get("objective") is not None and abs(d["objective"] - t["objective"]) > 1e-6 * max(1, abs(d["objective"])): bad.append(f"{p} 最適値 {d['objective']} / {t['objective']}")
        if {d.get("status"), t.get("status")} == {"optimal", "infeasible"}: bad.append(f"{p} 最適と実行不能")
    print("  食い違い:", bad or "なし")
    print(f"  {'問題':28s} {'def 状態 秒 根LP秒 下界 解 RSS':54s} | tiny 状態 秒 根LP秒 下界 解 RSS")
    for p in ps:
        cell = lambda r: f"{r['result'].get('status')[:4]} {sec(r):6.1f} {f(r['result'].get('root_lp_time'), '.1f'):>6s} {f(r['result'].get('bound')):>12s} {f(r['result'].get('objective')):>12s} {r.get('max_rss_mb', 0):>6}"
        print(f"  {p:28s} {cell(P[p]['def'])} | {cell(P[p]['tiny'])}  比 {(sec(P[p]['tiny']) + 10) / (sec(P[p]['def']) + 10):.2f}")

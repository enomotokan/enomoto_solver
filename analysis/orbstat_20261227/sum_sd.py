"""静的 (st) と動的 (dy) を同じ並び・同じ種で比べる。python3 sum_sd.py 結果.jsonl [...]。
比は 静的 / 動的 の (秒 + 10) の比 (1 より大きければ静的が損)。時間切れは上限の秒。新しい固定の数は ORBPP cond の行の new"""
import collections, json, math, re, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l); R[d["problem"], d["seed"], d["tag"]] = d
OK = ("optimal", "infeasible")
sec = lambda d: min(d["result"].get("time", d["tl"]), d["tl"]) if d["result"].get("status") in OK else d["tl"]
new = lambda d: next((int(m[1]) for v in d["vb"] if (m := re.search(r"ORBPP cond.* new (\d+)", v))), None)
f6 = lambda x: "-" if x is None else f"{x:.6g}"
G = collections.defaultdict(list); obj = collections.defaultdict(set); bad = 0
for (p, s, t), d in sorted(R.items()):
    if t != "st" or (p, s, "dy") not in R: continue
    e = R[p, s, "dy"]; a, b = d["result"], e["result"]; r = math.log((sec(d) + 10) / (sec(e) + 10)); G[p, new(d)].append(r)
    for x in (a, b):
        if x.get("status") == "optimal": obj[p.partition("__")[0]].add(round(x["objective"], 4))
        bad += x.get("status") not in OK + ("time_limit",)
    print(f"{p:26s} 種 {s} new {new(d)} 秒 {sec(d):5.1f} / {sec(e):5.1f} 比 {math.exp(r):.3f} ノード {a.get('nodes')} / {b.get('nodes')} 根 {f6(a.get('root_bound'))} / {f6(b.get('root_bound'))} 下界 {f6(a.get('bound'))} / {f6(b.get('bound'))} 主 {f6(a.get('objective'))} / {f6(b.get('objective'))} {a.get('status')}/{b.get('status')}")
print("\n問題ごと (種の幾何平均)、1 より大きいと静的が損")
for (p, n), v in sorted(G.items(), key=str): print(f"{p:26s} new {n} 比 {math.exp(sum(v)/len(v)):.3f} ({len(v)} 種: {' '.join('%.2f' % math.exp(x) for x in v)})")
print("最適値の食い違い", {k: v for k, v in obj.items() if len(v) > 1} or 0, "異常な終わり方", bad)

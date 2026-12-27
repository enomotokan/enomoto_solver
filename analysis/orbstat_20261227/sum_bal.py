"""既定 (def) と bal の比べ。python3 sum_bal.py 結果.jsonl [...]。比は bal / def の (秒 + 10) (1 より小さいと bal が得)。時間切れは上限の秒"""
import collections, json, math, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l); R[d["problem"], d["seed"], d["tag"]] = d
OK = ("optimal", "infeasible")
sec = lambda d: min(d["result"].get("time", d["tl"]), d["tl"]) if d["result"].get("status") in OK else d["tl"]
f6 = lambda x: "-" if x is None else f"{x:.6g}"
G = collections.defaultdict(list); obj = collections.defaultdict(set); bad = same = n = 0; ns = [0, 0]
for (p, s, t), d in sorted(R.items()):
    if t != "bal" or (p, s, "def") not in R: continue
    e = R[p, s, "def"]; a, b = e["result"], d["result"]; r = math.log((sec(d) + 10) / (sec(e) + 10)); G[p].append(r); n += 1
    for k, x in enumerate((a, b)):
        ns[k] += x.get("status") in OK; bad += x.get("status") not in OK + ("time_limit",)
        if x.get("status") == "optimal": obj[p.partition("__")[0]].add(round(x["objective"], 4))
    sm = all(a.get(k) == b.get(k) for k in ("status", "nodes", "root_bound", "objective", "bound")); same += sm
    ch = lambda d: ["dynamic" if "reverted" in v else "static" for v in d["vb"] if "ORBPP cond" in v]
    print(f"{p:26s} 種 {s} 秒 {sec(e):5.1f} → {sec(d):5.1f} 比 {math.exp(r):.3f} ノード {a.get('nodes')} → {b.get('nodes')} 根 {f6(a.get('root_bound'))} → {f6(b.get('root_bound'))} 下界 {f6(a.get('bound'))} → {f6(b.get('bound'))} 主 {f6(a.get('objective'))} → {f6(b.get('objective'))} {a.get('status')}/{b.get('status')}{' 同じ' if sm else ''}{'' if ch(e) == ch(d) else ' 選び方が違う'}")
print()
for p, v in sorted(G.items()): print(f"{p:26s} 比 {math.exp(sum(v)/len(v)):.3f} ({' '.join('%.2f' % math.exp(x) for x in v)})")
print("組", n, "同じ", same, "解けた数", *ns, "最適値の食い違い", {k: v for k, v in obj.items() if len(v) > 1} or 0, "異常", bad)

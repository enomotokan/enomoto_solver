"""2 つの札の道筋 (状態・節点・目的値・下界・根の下界) の違いを並べる。python3 cmp_path.py 結果.jsonl 札1 札2"""
import json, sys, math
D = {}
for d in map(json.loads, open(sys.argv[1])): D.setdefault((d["problem"], d["seed"]), {})[d["tag"]] = d["result"]
a, b = sys.argv[2:4]; f = lambda x: "-" if x is None else f"{x:.6g}"; k = lambda r: (r["status"], r["nodes"], f(r["objective"]), f(r["bound"]))
same, tl, ch, W = [], [], [], []
for p, v in sorted(D.items()):
    if a not in v or b not in v: continue
    x, y = v[a], v[b]; W.append((y["time"] + 10) / (x["time"] + 10))
    (same if k(x) == k(y) else tl if x["status"] == y["status"] == "time_limit" else ch).append((p, x, y))
print(f"組 {len(W)}: 同じ {len(same)}、どちらも時間切れで違う {len(tl)}、変わった {len(ch)}。(秒+10) の比 {math.exp(sum(map(math.log, W)) / len(W)):.3f}")
for n, L in (("変わった", ch), ("時間切れ同士", tl)):
    print("##", n)
    for p, x, y in L: print(f"  {p[0]+' s'+str(p[1]):28} {x['status'][:7]} {x['time']:.1f} n{x['nodes']} {f(x['objective'])}/{f(x['bound'])} -> {y['status'][:7]} {y['time']:.1f} n{y['nodes']} {f(y['objective'])}/{f(y['bound'])}  {(y['time']+10)/(x['time']+10):.3f}")

"""python3 tab_s.py res_s.jsonl: 直しの入 (on) 切 (off) の秒・解・下界の表"""
import json, math, sys, collections
R = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    x = json.loads(l); R[(x["p"], x["seed"])][x["tag"]] = x["r"]
f = lambda v: "-" if v is None else f"{v:.7g}"
S = []
print("| 問題 | 種 | 切: 状態・秒 | 入: 状態・秒 | 切: ノード | 入: ノード | 切: 解 / 下界 | 入: 解 / 下界 |\n|---|---|---|---|---|---|---|---|")
for (p, s), d in sorted(R.items()):
    on = [d[k] for k in ("on1", "on2") if k in d]; off = [d[k] for k in ("off1", "off2") if k in d]
    if not on or not off: continue
    g = lambda a: a[0]["status"] + " " + "・".join(f"{r['time']:.1f}" for r in a)
    print(f"| {p} | {s} | {g(off)} | {g(on)} | {off[0]['nodes']} | {on[0]['nodes']} | {f(off[0]['objective'])} / {f(off[0]['bound'])} | {f(on[0]['objective'])} / {f(on[0]['bound'])} |")
    if all(r["status"] == "optimal" for r in on + off):
        m = lambda a: sum(r["time"] for r in a) / len(a); S.append((m(on) + 1) / (m(off) + 1))
if S: print(f"\n両方で解けた {len(S)} 組の秒の比 (入/切、+1 秒) の幾何平均 {math.exp(sum(map(math.log, S)) / len(S)):.3f}")

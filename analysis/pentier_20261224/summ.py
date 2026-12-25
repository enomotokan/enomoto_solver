"""集計: python3 summ.py [res_p58.jsonl] [10teams を抜くなら x]
P58: 腕ごとに既定との比 (ずらし 10 秒の幾何平均、解けない回は上限)。同じ道 (状態・ノード数・目的値・下界が同じ) と、res_p58scan.jsonl で試しが走らなかった問題は比 1 とみる。
引数なし: 19 問 × 4 腕の表 (目的値、30・60・120 秒の暫定解、解けた時間)。"""
import json, math, sys
from collections import OrderedDict
from pathlib import Path
D = Path(__file__).resolve().parent
A = sys.argv[1:]; f = A[0] if A else "res_cmp.jsonl"; d = OrderedDict()
for l in open(D / f):
    r = json.loads(l); d.setdefault((r["problem"], r["seed"]), {})[r["arm"]] = r
for k, v in d.items():
    for a, r in v.items():
        if r["rc"] or r["status"] not in ("optimal", "time_limit") or max(r["viol"] or 0, r["intv"] or 0, r["dobj"] or 0) > 1e-6: print("要確認", k, a, r["rc"], r["status"], r["viol"], r["intv"], r["dobj"])
g = lambda x: "—" if x is None else f"{x:.7g}"
if "p58" not in f:
    for (p, s), v in d.items():
        print(f"\n{p} (種 {s})")
        for a, r in v.items():
            at = [min((o for w, o, _ in r["inc"] if w <= t), default=None) for t in (30, 60, 120)]
            print(f"  {a:5s} 30s {g(at[0]):>12s} 60s {g(at[1]):>12s} 120s {g(at[2]):>12s} 終わり {g(r['objective']):>12s} 下界 {g(r['bound']):>10s} {r['status']} {r['time']:.1f} 秒")
    sys.exit()
T = lambda r: r["time"] if r["status"] == "optimal" else r["tl"]
scan = [json.loads(l) for l in open(D / "res_p58scan.jsonl")]; seeds = sorted({s for _, s in d})
for a in ("p", "t", "nolp"):
    q = [(0.0, r["problem"], r, r) for s in seeds for r in scan if not r["pen"] and not ("x" in A[1:] and r["problem"] == "10teams")]; same = 0; idle = len(q)
    for (p, s), v in d.items():
        if "def" not in v or a not in v or ("x" in A[1:] and p == "10teams"): continue
        b = v["def"]
        r = v[a]
        if b["status"] == r["status"] == "optimal" and (b["nodes"], b["objective"], b["bound"]) == (r["nodes"], r["objective"], r["bound"]): same += 1; q.append((0.0, p, b, r)); continue
        if b["status"] == r["status"] == "optimal" and abs(b["objective"] - r["objective"]) > 1e-6 * max(1, abs(b["objective"])): print("食い違い", p, a, b["objective"], r["objective"])
        q.append((math.log((T(r) + 10) / (T(b) + 10)), p, b, r))
    if not q: continue
    n = len(q); m = sum(x[0] for x in q) / n; sd = math.sqrt(sum((x[0] - m) ** 2 for x in q) / max(1, n - 1)); h = 2 * sd / math.sqrt(n)
    print(f"\n== {a}: {n} 組、比 {math.exp(m):.4f} [{math.exp(m - h):.3f}, {math.exp(m + h):.3f}] 解けた数 (試しなしの問題は 90 秒) {sum(x[2]['status'] == 'optimal' for x in q)} → {sum(x[3]['status'] == 'optimal' for x in q)}、試しなし {idle}・同じ道 {same}")
    for e, p, b, r in sorted(q, key=lambda x: x[0]):
        if r["pen"]: print(f"  {p:22s} 比 {math.exp(e):.3f}  {T(b):6.1f} → {T(r):6.1f} 秒  目的値 {g(b['objective'])} → {g(r['objective'])}  下界 {g(b['bound'])} → {g(r['bound'])}  ノード {b['nodes']} → {r['nodes']}")

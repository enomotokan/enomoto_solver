"""両方が解けた組のうち、当方が 1.5 倍以上かつ 5 秒以上遅いものの表: python table.py [比=1.5] [差=5]  (../rel240g_20261228/res_s*.jsonl、相対ギャップ 1e-4)"""
import collections, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent.parent / "rel240g_20261228"; RT = float(sys.argv[1]) if len(sys.argv) > 1 else 1.5; DF = float(sys.argv[2]) if len(sys.argv) > 2 else 5
R = {}
for f in sorted(D.glob("res_s*.jsonl")) + sorted(D.glob("res_fix_s*.jsonl")):  # 測り直し (res_fix) があればそちらを使う
    for r in map(json.loads, open(f)):
        if r["gap"] > 0 and r["tl"] == 600 and (r["status"] != "crash" or (r["problem"], r["th"], r["perm"], r["solver"]) not in R): R[r["problem"], r["th"], r["perm"], r["solver"]] = r
OK = ("optimal", "infeasible")
def pair(p, th, q):
    a, b = R.get((p, th, q, "ours")), R.get((p, th, q, "highs"))
    return (a, b) if a and b else None
def slow(x): return bool(x) and x[0]["status"] in OK and x[1]["status"] in OK and x[0]["time"] >= RT * x[1]["time"] and x[0]["time"] - x[1]["time"] >= DF
def sec(r): return "まだ" if r is None else f"{r['time']:.1f}" if r["status"] in OK else "時間切れ" if r["status"] == "time_limit" else r["status"]
for th in (1, 4):
    P = sorted({k[0] for k in R if k[1] == th}); n = [sum(pair(p, th, q) is not None for p in P) for q in (0, 240)]; both = [sum(1 for p in P if (x := pair(p, th, q)) and all(r["status"] in OK for r in x)) for q in (0, 240)]
    T = collections.defaultdict(list)
    for p in P:
        x = [pair(p, th, q) for q in (0, 240)]; s = [slow(y) for y in x]
        if any(s): T[0 if all(s) else 1].append((p, x, s))
    print(f"\n## {th}T (組がそろった数: 元 {n[0]}・並べ替え {n[1]}、両方が解けた数: 元 {both[0]}・並べ替え {both[1]})")
    for g, t in ((0, "両方の並びで遅い"), (1, "片方の並びだけで遅い (太字が当てはまる側)")):
        print(f"\n### {t}: {len(T[g])} 問\n\n| 問題 | 元: 当方 | 元: HiGHS | 比 | 並べ替え: 当方 | 並べ替え: HiGHS | 比 | 節点 (当方/HiGHS、元 → 並べ替え) |\n|---|---|---|---|---|---|---|---|")
        for p, x, s in sorted(T[g], key=lambda a: -sum(y[0]["time"] - y[1]["time"] for y, z in zip(a[1], a[2]) if z)):
            c = []
            for y, z in zip(x, s):
                a, b = y or (None, None); r = f"{a['time'] / b['time']:.2f}" if y and a["status"] in OK and b["status"] in OK else "—"; c += [sec(a), sec(b), f"**{r}**" if z else r]
            print("|", p, "|", " | ".join(c), "|", " → ".join(f"{y[0].get('nodes')}/{y[1].get('nodes')}" if y else "まだ" for y in x), "|")

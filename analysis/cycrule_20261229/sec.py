"""bench*.jsonl の集計: python sec.py bench.jsonl [腕/元 ...]  (既定 c/0)。README 4 節の線で判定する。答えは解けた腕どうしを問題ごとに突き合わせる"""
import collections, json, math, sys
R = [json.loads(l) for l in open(sys.argv[1])]; D = {(r["p"], r["th"], r["cond"], r["arm"]): r for r in R}
for pr in sys.argv[2:] or ["c/0"]:
    a, b = pr.split("/"); print(f"\n{pr}\n\n| 問題 | スレッド | 条件ごとの秒 ({b} → {a}) | 比の幾何平均 | 速い/遅い | 判定 |\n|---|---|---|---|---|---|")
    for p, th in dict.fromkeys((r["p"], r["th"]) for r in R):
        c = [k[2] for k in D if k[:2] == (p, th) and k[3] == a and (p, th, k[2], b) in D]
        if not c: continue
        s, q = [], []
        for x in c:
            u, v = D[p, th, x, b], D[p, th, x, a]; f = lambda r: ("≥" if r["status"] == "time_limit" else "") + f"{min(r.get('time') or r['tl'], r['tl']):.1f}" + ("!" if r["status"] not in ("optimal", "time_limit") else "")
            s.append(f"{x}: {f(u)} → {f(v)}"); q.append(min(v.get("time") or v["tl"], v["tl"]) / min(u.get("time") or u["tl"], u["tl"]))
        g = math.exp(sum(map(math.log, q)) / len(q)); w, l = sum(x < 1 for x in q), sum(x > 1 for x in q)
        print(f"| {p} | {th} | {'、'.join(s)} | {g:.3f} | {w}/{l} | {'効く' if g <= .9 and w >= 4 else '害' if g >= 1.1 and l >= 4 else '—'} |")
o = collections.defaultdict(list)
for r in R:
    if r["status"] == "optimal": o[r["p"]].append(r["objective"])
print("\n答えの幅 (解けた腕どうし、相対):", {p: float(f"{(max(v) - min(v)) / max(1, abs(min(v))):.1e}") for p, v in o.items()}, "解けた・上限以外:", [(r["p"], r["th"], r["cond"], r["arm"], r["status"]) for r in R if r["status"] not in ("optimal", "time_limit")])

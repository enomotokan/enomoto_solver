"""直列の計測 (既定 rdef と試作 rdc の組) の集計: python3 serialtab.py <結果.jsonl> [母数の問題数=58]
秒は (秒+1) の比。問題ごとに種の対数を平均してから、問題の間で平均する (幅 = 2 標準誤差)。母数に直した値 = 測らなかった問題 (行が 1 つも消えない) を比 1 として加えたもの。時間切れは制限の秒のまま入れる。"""
import json, math, statistics as st, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["problem"], r["th"], r["seed"], r["tag"]] = r
N = int(sys.argv[2]) if len(sys.argv) > 2 else 58; ok = lambda r: r["result"]["status"] in ("optimal", "infeasible"); T = lambda r: r["result"]["time"]
def mean(x):
    if len(x) < 2: return "-"
    m, s = st.mean(x), 2 * st.stdev(x) / len(x) ** .5; return "%.3f [%.3f, %.3f]" % tuple(math.exp(v) for v in (m, m - s, m + s))
print("行", len(R), "版", {r["src"] for r in R.values()}, "crash", sum("crash" in r["result"]["status"] for r in R.values()), "警告", sum(bool(r["result"].get("warn")) for r in R.values()))
f = lambda v: "-" if v is None else "%.7g" % v
for th in sorted({k[1] for k in R}):
    D = {}
    for (p, t, s, a) in R:
        if t == th and a == "rdef" and (p, t, s, "rdc") in R: D.setdefault(p, []).append((s, R[p, t, s, "rdef"], R[p, t, s, "rdc"]))
    al = [v for x in D.values() for v in x]; print(f"\n== {th}T: 問題 {len(D)}、組 {len(al)}、解けた {sum(ok(a) for _, a, _ in al)} → {sum(ok(b) for _, _, b in al)}")
    for name, g in (("秒", lambda r: T(r) + 1), ("手間", lambda r: (r["work"] or 0) + 1)):
        L = [st.mean(math.log(g(b) / g(a)) for _, a, b in x) for x in D.values()]; print(name, "該当だけ", mean(L), f"| {N} 問に直す", mean(L + [0.0] * (N - len(L))))
    for s in sorted({v[0] for v in al}): print("  種", s, "秒", mean([math.log((T(b) + 1) / (T(a) + 1)) for x in D.values() for q, a, b in x if q == s]))
    print("| 問題 | 秒 (種ごと) 既定 → 試作 | 比 | ノード | 下界・解 (解けないとき) |\n|---|---|---:|---|---|")
    for p, x in D.items():
        for s, a, b in x:
            u, v = a["result"], b["result"]
            if ok(a) and ok(b) and abs(u["objective"] - v["objective"]) > 1e-6 * max(1, abs(u["objective"])): print("値の食い違い", p, s, u["objective"], v["objective"])
        print("| %s | %s | %.3f | %s | %s |" % (p, "、".join("%.1f → %.1f" % (T(a), T(b)) for _, a, b in x), math.exp(st.mean(math.log((T(b) + 1) / (T(a) + 1)) for _, a, b in x)), "、".join("%s → %s" % (a["result"]["nodes"], b["result"]["nodes"]) for _, a, b in x), "、".join("%s/%s → %s/%s" % (f(a["result"]["bound"]), f(a["result"]["objective"]), f(b["result"]["bound"]), f(b["result"]["objective"])) for _, a, b in x if not (ok(a) and ok(b)))))

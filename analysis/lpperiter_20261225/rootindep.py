"""根だけの形 (root) と既定 (rdef) の組を、問題ごとに種をならして読む: python3 rootindep.py <結果.jsonl> [種の一覧 例 4,5,6,7]
比は root / rdef。秒は 1 秒ずらし、手間 (work) は 1 ずらし、根の LP は 0.1 秒ずらし。幅は問題ごとの平均の対数の ±2 標準誤差 (1 問だけなら組ごと)。
手間は解けた組だけでも出す (時間切れの手間は、同じ秒にどれだけ進んだかでしかない)。"""
import collections, json, math, statistics as st, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
if len(sys.argv) > 2: S = set(map(int, sys.argv[2].split(","))); rows = [r for r in rows if r["seed"] in S]
print("行", len(rows), "版", {r["src"] for r in rows}, "crash", sum("crash" in r["result"]["status"] for r in rows), "警告", sum(bool(r["result"].get("warn")) for r in rows), "手間なし", sum(r.get("work") is None for r in rows))
R = collections.defaultdict(dict)
for r in rows: R[r["problem"], r["seed"]][r["tag"]] = r
P = {k: v for k, v in R.items() if len(v) == 2}
ok = lambda r: r["result"]["status"] in ("optimal", "infeasible")
T = lambda r: r["result"]["time"]; W = lambda r: r["work"]; L = lambda r: r["result"].get("root_lp_time")
def ratio(f, sh, keep=lambda k, v: True):
    d = collections.defaultdict(list)
    for k, v in P.items():
        a, b = f(v["rdef"]), f(v["root"])
        if a is not None and b is not None and keep(k, v): d[k[0]].append(math.log((b + sh) / (a + sh)))
    x = [st.mean(v) for v in d.values()] if len(d) > 1 else [y for v in d.values() for y in v]
    if len(x) < 2: return "-"
    m, s = st.mean(x), 2 * st.stdev(x) / len(x) ** .5
    return "%.3f [%.3f, %.3f] (%d)" % (math.exp(m), math.exp(m - s), math.exp(m + s), len(x))
both = lambda k, v: ok(v["rdef"]) and ok(v["root"]); no10 = lambda k, v: k[0] != "10teams"
print("組", len(P), "解けた rdef/root", sum(ok(v["rdef"]) for v in P.values()), sum(ok(v["root"]) for v in P.values()))
for n, f, sh in (("秒", T, 1), ("手間", W, 1), ("根の LP の秒", L, .1)):
    print(n, "全部", ratio(f, sh), "| 両方解けた", ratio(f, sh, both), "| 10teams を除く", ratio(f, sh, no10))
for s in sorted({k[1] for k in P}): print("  種", s, "秒", ratio(T, 1, lambda k, v: k[1] == s), "手間", ratio(W, 1, lambda k, v: k[1] == s))
same = sum((v["rdef"]["result"]["nodes"], v["rdef"]["result"]["objective"]) == (v["root"]["result"]["nodes"], v["root"]["result"]["objective"]) for v in P.values())
print("ノード数と値が同じ組", same)
for k, v in P.items():
    a, b = v["rdef"]["result"], v["root"]["result"]
    if both(k, v) and a["objective"] is not None and abs(a["objective"] - b["objective"]) > 1e-6 * max(1, abs(a["objective"])): print("値の食い違い", k, a["objective"], b["objective"])
    if ok(v["rdef"]) != ok(v["root"]): print("片方だけ解けた", k, a["status"], round(a["time"], 1), b["status"], round(b["time"], 1))
d = collections.defaultdict(list)
for k, v in P.items(): d[k[0]].append((math.log((T(v["root"]) + 1) / (T(v["rdef"]) + 1)), math.log((W(v["root"]) + 1) / (W(v["rdef"]) + 1)) if W(v["root"]) and W(v["rdef"]) else 0, T(v["rdef"]), T(v["root"])))
print("問題ごと (種をならした秒の比が 1.1 倍以上ずれたもの): 問題 秒の比 手間の比 | 種ごとの秒 rdef→root")
for n, x in sorted(d.items(), key=lambda t: st.mean(y[0] for y in t[1])):
    a = st.mean(y[0] for y in x)
    if abs(a) > math.log(1.1): print("  %-26s %.2f %.2f | %s" % (n, math.exp(a), math.exp(st.mean(y[1] for y in x)), "  ".join("%.1f→%.1f" % y[2:] for y in x)))

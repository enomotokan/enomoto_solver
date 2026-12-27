"""P58 の腕を既定と比べる: python3 p58tab.py <結果.jsonl> <count256.jsonl> [腕…]。道筋が同じ = ノード数・値・手間が全部同じ。消せる行・止める書き換えのある問題とない問題に分ける。"""
import json, math, statistics as st, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["problem"], r["tag"]] = r
C = {}
for l in open(sys.argv[2]): r = json.loads(l); C[r["problem"]] = (sum(x[0] for x in r["pre"]), sum(min(x[2], x[3]) for x in r["sign"]))
P = sorted({k[0] for k in R}); print("行", len(R), "版", {r["src"] for r in R.values()}, "crash", sum("crash" in r["result"]["status"] for r in R.values()), "警告", sum(bool(r["result"].get("warn")) for r in R.values()))
ok = lambda r: r["result"]["status"] in ("optimal", "infeasible"); T = lambda r: r["result"]["time"]
def ratio(x):
    x = [math.log(v) for v in x]
    if len(x) < 2: return "-"
    m, s = st.mean(x), 2 * st.stdev(x) / len(x) ** .5; return "%.3f [%.3f, %.3f] (%d)" % (math.exp(m), math.exp(m - s), math.exp(m + s), len(x))
for a, i in ((t, 0 if t == "rdc" else 1) for t in (sys.argv[3:] or ("rdc", "signm"))):
    D = {p: (R[p, "rdef"], R[p, a]) for p in P if (p, "rdef") in R and (p, a) in R}
    ident = {p for p, (x, y) in D.items() if (x["result"]["nodes"], x["result"]["objective"], x["work"]) == (y["result"]["nodes"], y["result"]["objective"], y["work"])}; hit = {p for p in D if C.get(p, (0, 0))[i] > 0}
    print(f"\n== {a}: 解けた {sum(ok(x) for x, y in D.values())} → {sum(ok(y) for x, y in D.values())}、働く見込みの問題 {len(hit)}、道筋が全部同じ {len(ident)}")
    print("働かないのに道筋が違う:", [(p, D[p][0]["result"]["status"], D[p][0]["result"]["nodes"], D[p][1]["result"]["nodes"], D[p][0]["work"], D[p][1]["work"]) for p in sorted(set(D) - hit - ident)])
    print("秒の比 全部", ratio([(T(y) + 1) / (T(x) + 1) for x, y in D.values()]), "| 働く問題だけ", ratio([(T(D[p][1]) + 1) / (T(D[p][0]) + 1) for p in hit]), "| 手間", ratio([(y["work"] + 1) / (x["work"] + 1) for x, y in D.values() if x["work"] and y["work"]]))
    for p, (x, y) in D.items():
        u, v = x["result"], y["result"]
        if ok(x) and ok(y) and u["objective"] is not None and abs(u["objective"] - v["objective"]) > 1e-6 * max(1, abs(u["objective"])): print("値の食い違い", p, u["objective"], v["objective"])
        if p in hit: print("  %-22s %6.1f → %6.1f 秒  %s → %s ノード  %s → %s" % (p, T(x), T(y), u["nodes"], v["nodes"], u["status"], v["status"]))

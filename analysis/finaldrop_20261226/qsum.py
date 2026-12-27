"""P58 の 3 通り (×1・q1・q2) の FINALDROP 入 ÷ 切。python3 qsum.py res.jsonl
比は (秒+10) と最大 RSS の幾何平均 (時間切れは上限の秒)、95% は問題ごとに 3 通りを一緒に引き直した bootstrap 10000 回。"""
import json, math, random, sys
R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["problem"], r["tag"]] = r
ok = lambda r: r["result"].get("status") in ("optimal", "Optimal")
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
def boot(d):  # d: [(問題, log 比)]
    g = {}
    for p, x in d: g.setdefault(p, []).append(x)
    ks = sorted(g); rnd = random.Random(1); bs = []
    for _ in range(10000):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s) / len(s)))
    bs.sort(); return f"{math.exp(sum(x for _, x in d) / len(d)):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}]"
P = sorted({p for p, t in R if (p, "fd0") in R and (p, "fd1") in R})
for name, f in [("×1", lambda p: "__q" not in p), ("q1", lambda p: p.endswith("__q1")), ("q2", lambda p: p.endswith("__q2")), ("3 通り", lambda p: True)]:
    q = [(p.split("__q")[0], R[p, "fd0"], R[p, "fd1"]) for p in P if f(p)]; b = [x for x in q if ok(x[1]) and ok(x[2])]
    if not b: continue
    print(f"| {name} | {len(q)} | {boot([(p, math.log((sec(c)+10)/(sec(a)+10))) for p, a, c in q])} | {boot([(p, math.log((sec(c)+10)/(sec(a)+10))) for p, a, c in b])} (n={len(b)}) | {boot([(p, math.log(c['rss_kb']/a['rss_kb'])) for p, a, c in q])} | {sum(ok(a) for _, a, _ in q)}→{sum(ok(c) for *_, c in q)} |")
print("状態", {s: sum(r["result"].get("status") == s for r in R.values()) for s in {r["result"].get("status") for r in R.values()}})
print("目的値の食い違い", [(p, R[p, "fd0"]["result"]["objective"], R[p, "fd1"]["result"]["objective"]) for p in P if ok(R[p, "fd0"]) and ok(R[p, "fd1"]) and abs(R[p, "fd0"]["result"]["objective"] - R[p, "fd1"]["result"]["objective"]) > 1e-6 * max(1, abs(R[p, "fd0"]["result"]["objective"]))])
print("切だけ解けた", [p for p in P if ok(R[p, "fd0"]) and not ok(R[p, "fd1"])], "入だけ", [p for p in P if ok(R[p, "fd1"]) and not ok(R[p, "fd0"])])

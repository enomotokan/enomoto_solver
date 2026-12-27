"""段 1 の集計。python3 sum1.py res_s1_t1.jsonl sig_s1.json > sum_s1.txt (決めは README.md)。"""
import json, math, random, sys
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
P = json.load(open("problems1.json")); R = {}
G = json.load(open(sys.argv[2]))  # 道筋の印 (mksig.py)
for r in map(json.loads, open(sys.argv[1])): r["sig"] = G.get(f"{r['tag']}_{r['problem']}_s{r['seed']}"); R[(r["problem"], r["seed"])] = r
ORD = {1: 11, 2: 12}; ARMS = "abcde"
def gm(g, k=10000):
    ks = sorted(g); v = [x for q in ks for x in g[q]]
    if not v: return "-"
    rnd = random.Random(1); bs = []
    for _ in range(k):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(sum(s) / len(s))
    bs.sort(); return f"{math.exp(sum(v)/len(v)):.3f} [{math.exp(bs[int(k*.025)]):.3f}, {math.exp(bs[int(k*.975)]):.3f}] (組 {len(v)}、問題 {len(ks)})"
def same(a, c):
    f = lambda r: (r["result"].get("nodes"), r.get("sig"))
    return ok(a) and ok(c) and a["sig"] is not None and f(a) == f(c)
for name in ("sens", "ctl"):
    ps = [p for p in P[name] if any((p, s) in R for s in ORD)]
    print(f"== {name} {len(ps)} 問")
    L = {}
    for k in ARMS:
        g, sm, df, sv = {}, {}, {}, [0, 0]
        for p in ps:
            for s, o in ORD.items():
                a, c = R.get((p, s)), R.get((f"{p}__{k}{o}", s))
                if not a or not c: continue
                x = math.log((sec(c) + 10) / (sec(a) + 10)); g.setdefault(p, []).append(x); sv[0] += ok(a); sv[1] += ok(c)
                if same(a, c): sm.setdefault(p, []).append(math.log(sec(c) / max(sec(a), 1e-3)))
                else: df.setdefault(p, []).append(x)
        L[k] = [x for v in g.values() for x in v]
        print(f"{k} / ×1  {gm(g)} 解けた {sv[0]}→{sv[1]} | 同じ道筋の秒の比 {gm(sm)} | 道筋の違う組 {gm(df)}")
    m = {k: sum(v) / len(v) for k, v in L.items() if v}
    if m.get("e"): print("e の損に対する割合 (log):", {k: round(v / m["e"], 2) for k, v in m.items()})
print("== 問題ごと (種1/種2 の秒/節点)、×1 a b c d e")
f = lambda r: "-" if not r else (f"{sec(r):.1f}" if ok(r) else "TL") + f"/{r['result'].get('nodes')}"
for p in P["sens"] + P["ctl"]:
    print(p, *(" ".join(f(R.get((p if k == "x" else f"{p}__{k}{o}", s))) for s, o in ORD.items()) for k in "x" + ARMS), sep=" | ")
obj = {}
for (p, s), r in R.items():
    if ok(r): obj.setdefault(p.split("__")[0], []).append(r["result"]["objective"])
print("目的の不一致", [p for p, v in obj.items() if max(v) - min(v) > 1e-6 * max(1, abs(v[0]))], "解けた・時間切れ以外", [(k, r["result"]["status"]) for k, r in R.items() if r["result"]["status"] in ("crash", "hang")])

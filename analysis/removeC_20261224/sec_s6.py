"""腕ごとの秒の比 (4T。1 本ずつ走らせた結果だけに使う)。python3 sec_s6.py <基準の札> <上限の秒> res.jsonl… : (秒 + 1)・(秒 + 10) の比の幾何平均と 95% 区間 (時間切れは上限の秒とみなす)、解けた数、大きく違う問題"""
import json, math, sys
b, tl = sys.argv[1], float(sys.argv[2]); d = {}
for f in sys.argv[3:]:
    for l in open(f):
        r = json.loads(l); x = r["result"]; d[(r["tag"], r["problem"], r["seed"])] = (min(x.get("time") or tl, tl) if x["status"] == "optimal" else tl, x)
for a in dict.fromkeys(k[0] for k in d if k[0] != b):
    K = [k[1:] for k in d if k[0] == a and (b, *k[1:]) in d]; o = []
    for s in (1, 10):
        L = {}
        for p, q in K: L.setdefault(p, []).append(math.log((d[(a, p, q)][0] + s) / (d[(b, p, q)][0] + s)))
        V = [sum(v) / len(v) for v in L.values()]; m = sum(V) / len(V); se = math.sqrt(sum((v - m) ** 2 for v in V) / max(1, len(V) - 1) / len(V))
        o.append(f"+{s}: {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]")
    n = lambda t: sum(d[(t, *k)][1]["status"] == "optimal" for k in K)
    big = sorted(((d[(a, *k)][0] + 1) / (d[(b, *k)][0] + 1), k) for k in K); big = [x for x in big if not 0.7 < x[0] < 1.4]
    bad = [k for k in K if d[(a, *k)][1]["status"] == d[(b, *k)][1]["status"] == "optimal" and abs(d[(a, *k)][1]["objective"] - d[(b, *k)][1]["objective"]) > 1e-6 * max(1, abs(d[(b, *k)][1]["objective"]))]
    print(a, len(K), "本", *o, f"解けた {n(b)} → {n(a)}", "目的値の違い", bad); print("   ", "  ".join(f"{p}/{s} {q:.2f}" for q, (p, s) in big))

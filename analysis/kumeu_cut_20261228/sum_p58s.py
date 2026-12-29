"""P58 の (秒 + 10) の比 new/old の幾何平均を 1T ×1・1T q1・4T ×1 ごとに出し、比が 5% 以上動いた問題を並べる。python3 sum_p58s.py 結果.jsonl"""
import collections, json, math, sys
R = {}
for l in open(sys.argv[1]): d = json.loads(l); R[d["problem"], d["tag"]] = d
ok = lambda d: d["result"].get("status") in ("optimal", "infeasible")
sec = lambda d: min(d["result"]["time"], d["tl"]) if ok(d) else d["tl"]
G = collections.defaultdict(list)
for (p, t), b in R.items():
    if not t.startswith("old") or (p, "new" + t[3:]) not in R: continue
    a = R[p, "new" + t[3:]]; r = math.log((sec(a) + 10) / (sec(b) + 10)); g = t[3:] + "T " + ("q1" if "__" in p else "x1"); G[g].append(r)
    x, y = b["result"], a["result"]; same = all(x.get(k) == y.get(k) for k in ("nodes", "root_bound", "objective"))
    if ok(a) and ok(b) and abs(x["objective"] - y["objective"]) > 1e-5 * max(1, abs(x["objective"])) if x.get("objective") is not None and y.get("objective") is not None else False: print("目的値が違う", p, x["objective"], y["objective"])
    if abs(r) > 0.05 or not same and (ok(a) or ok(b)): print(f"{g} {p:26s} {sec(b):6.2f} -> {sec(a):6.2f} 比 {math.exp(r):.3f} ノード {x.get('nodes')} -> {y.get('nodes')} {x.get('status')}/{y.get('status')}{' 同じ道筋' if same else ''}")
for g in sorted(G): print(g, "組", len(G[g]), "比 %.4f" % math.exp(sum(G[g]) / len(G[g])))

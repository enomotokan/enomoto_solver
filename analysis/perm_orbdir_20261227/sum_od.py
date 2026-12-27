"""既定 (def) と試作 (g) の (秒 + 10) の幾何平均の比。python3 sum_od.py 結果.jsonl [...]。
P58 の比は、結果にない問題 (順を選び直す所に来ず道筋が同じ) を比 1 として 58 問で割る。時間切れは上限の秒。種は問題ごとに平均してから使う"""
import collections, json, math, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        d = json.loads(l); R[d["problem"], d["seed"], d["tag"]] = d
OK = ("optimal", "infeasible")
sec = lambda d: min(d["result"].get("time", d["tl"]), d["tl"]) if d["result"].get("status") in OK else d["tl"]
A = collections.defaultdict(lambda: collections.defaultdict(list)); obj = collections.defaultdict(set); ns = [0, 0]
for (p, s, t), d in sorted(R.items()):
    if t != "g" or (p, s, "def") not in R: continue
    b = R[p, s, "def"]; r = math.log((sec(d) + 10) / (sec(b) + 10)); n, _, q = p.partition("__"); A[q or "x1"][n].append(r)
    B, G = b["result"], d["result"]; ns[0] += B.get("status") in OK; ns[1] += G.get("status") in OK
    for x in (B, G):
        if x.get("status") == "optimal": obj[n].add(round(x["objective"], 4))
    same = all(B.get(k) == G.get(k) for k in ("status", "nodes", "root_bound", "objective"))
    print(f"{p:24s} 種 {s} 秒 {sec(b):6.2f} → {sec(d):6.2f} 比 {math.exp(r):.3f} ノード {B.get('nodes')} → {G.get('nodes')} {B.get('status')}/{G.get('status')}" + (" 同じ道" if same else ""))
tot = []
for q in sorted(A):
    m = {n: sum(v) / len(v) for n, v in A[q].items()}; print(q, {n: round(math.exp(v), 3) for n, v in m.items()}, "P58 の比 %.4f" % math.exp(sum(m.values()) / 58)); tot.append(sum(m.values()) / 58)
if tot: print("並びの平均 P58 の比 %.4f" % math.exp(sum(tot) / len(tot)), "解けた数", *ns, "| 最適値の食い違い", {n: v for n, v in obj.items() if len(v) > 1} or 0)
